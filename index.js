#!/usr/bin/env node
const fs = require('fs');
const path = require('path');
const http = require('http');
const https = require('https');
const os = require('os');
const tls = require('tls');
const { execFileSync } = require('child_process');

// 1. Helper to read and parse local .env from current working directory (project root)
function getLiferayConfig() {
    const envPath = path.join(process.cwd(), '.env');
    if (!fs.existsSync(envPath)) {
        return null;
    }
    
    const config = {};
    try {
        const content = fs.readFileSync(envPath, 'utf8');
        content.split(/\r?\n/).forEach(line => {
            const trimmed = line.trim();
            if (trimmed && !trimmed.startsWith('#') && trimmed.includes('=')) {
                const [key, ...valParts] = trimmed.split('=');
                const val = valParts.join('=').trim().replace(/^['"]|['"]$/g, '');
                config[key.trim()] = val;
            }
        });
    } catch (e) {
        return null;
    }
    
    return {
        host: config.LIFERAY_HOST || 'https://localhost',
        email: config.LIFERAY_ADMIN_EMAIL_ADDRESS || '',
        password: config.LIFERAY_ADMIN_PASSWORD || '',
        allowRemoteHost: String(config.LDA_ALLOW_REMOTE_HOST || '').trim().toLowerCase() === 'true'
    };
}


// 2. TLS: the local LDM host is verified against mkcert's root CA, every other host the normal way.
// LDM serves a project with SSL on its own host name (meta "host_name") with a certificate mkcert issues. Node
// never reads the operating system's trust store, so mkcert's root CA is added for that host only, per request.
// Only when the CA cannot be found does the LDM host, and no other, go unverified.
// lib/lda/tls.py makes the same decision for the Python scripts; keep the two in step.
function mkcertCaRootCandidates(env = process.env, platform = process.platform, home = os.homedir()) {
    const folders = [];
    if (env.CAROOT) folders.push(env.CAROOT);
    if (platform === 'win32') {
        if (env.LOCALAPPDATA) folders.push(path.join(env.LOCALAPPDATA, 'mkcert'));
    } else if (platform === 'darwin') {
        folders.push(path.join(home, 'Library', 'Application Support', 'mkcert'));
    } else {
        if (env.XDG_DATA_HOME) folders.push(path.join(env.XDG_DATA_HOME, 'mkcert'));
        folders.push(path.join(home, '.local', 'share', 'mkcert'));
    }
    return folders;
}

let cachedCaFile;
function mkcertCaFile() {
    if (cachedCaFile !== undefined) return cachedCaFile;
    cachedCaFile = null;
    const folders = mkcertCaRootCandidates();
    try {
        const caroot = execFileSync('mkcert', ['-CAROOT'], { encoding: 'utf8', timeout: 10000, stdio: ['ignore', 'pipe', 'ignore'] }).trim();
        if (caroot) folders.push(caroot);
    } catch (e) {
        // mkcert is not on the PATH: the default folders are all there is
    }
    for (const folder of folders) {
        const file = path.join(folder, 'rootCA.pem');
        if (fs.existsSync(file)) {
            cachedCaFile = file;
            break;
        }
    }
    return cachedCaFile;
}

function findMeta(start = process.cwd()) {
    let folder = path.resolve(start);
    while (true) {
        const candidate = path.join(folder, 'meta');
        if (fs.existsSync(candidate) && fs.statSync(candidate).isFile()) return candidate;
        const parent = path.dirname(folder);
        if (parent === folder) return null;
        folder = parent;
    }
}

// Host names of the local LDM instance: the project's host_name from meta (never from .env), and localhost.
function localHosts(start) {
    const hosts = new Set(['localhost']);
    const metaPath = findMeta(start);
    if (metaPath) {
        try {
            const meta = JSON.parse(fs.readFileSync(metaPath, 'utf8').replace(/^\uFEFF/, ''));
            if (meta && typeof meta.host_name === 'string' && meta.host_name.trim()) {
                hosts.add(meta.host_name.trim().toLowerCase());
            }
        } catch (e) {
            // not LDM's JSON meta: only localhost counts as local
        }
    }
    return hosts;
}

function isLocalHost(hostname, hosts = localHosts()) {
    const host = (hostname || '').toLowerCase();
    if (!host) return false;
    if (host === 'localhost' || host.endsWith('.localhost')) return true;
    return hosts.has(host);
}

// Extra https.request options for a host: none for other hosts, mkcert's CA for the LDM host.
function tlsOptions(hostname, { hosts, caFile } = {}) {
    if (!isLocalHost(hostname, hosts || localHosts())) return {};
    const file = caFile !== undefined ? caFile : mkcertCaFile();
    if (!file) return { rejectUnauthorized: false };
    return { ca: [...tls.rootCertificates, fs.readFileSync(file, 'utf8')] };
}

// Why the proxy refuses to call the host, or '' when it may (#475). LDA uses an administrator account and changes
// data, so it talks only to the LDM project's own instance (meta host_name, never .env, or localhost), unless .env
// has LDA_ALLOW_REMOTE_HOST=true, which only the person adds. lda.env.host_problem says the same for the scripts.
function hostProblem(host, allowRemoteHost, hosts = localHosts()) {
    let hostname = '';
    try {
        hostname = new URL(host).hostname;
    } catch (e) {
        // an invalid URL is not local; makeHttpRequest reports it
    }
    if (isLocalHost(hostname, hosts) || allowRemoteHost) return '';
    const project = [...hosts].filter((h) => h !== 'localhost').sort().join(', ') || 'none: no LDM meta file found';
    return `LIFERAY_HOST in .env is ${host}, which is not this LDM project's host (${project}). LDA uses an ` +
        `administrator account and changes data, so it works only on the project's local LDM instance. Set ` +
        `LIFERAY_HOST to the project's URL (https://<host_name from meta>). To work on another instance on purpose, ` +
        `add LDA_ALLOW_REMOTE_HOST=true to .env yourself.`;
}

const CERTIFICATE_ERRORS = new Set([
    'CERT_HAS_EXPIRED', 'DEPTH_ZERO_SELF_SIGNED_CERT', 'ERR_TLS_CERT_ALTNAME_INVALID', 'SELF_SIGNED_CERT_IN_CHAIN',
    'UNABLE_TO_GET_ISSUER_CERT', 'UNABLE_TO_GET_ISSUER_CERT_LOCALLY', 'UNABLE_TO_VERIFY_LEAF_SIGNATURE'
]);

// 3. Pure Node.js HTTP/HTTPS Client (zero-dependency, Basic Auth, TLS as above)
function makeHttpRequest(config, endpointPath, method = 'GET', payload = null) {
    return new Promise((resolve, reject) => {
        if (!config) {
            return reject(new Error("No active local .env configuration found. This project might not be initialized yet. Run '/lda:init' first."));
        }
        
        const problem = hostProblem(config.host, config.allowRemoteHost);
        if (problem) {
            return reject(new Error(problem));
        }

        // Normalize endpoint path to avoid double slashes
        const normalizedPath = '/' + endpointPath.replace(/^\//, '');
        const targetUrlStr = `${config.host}${normalizedPath}`;
        
        let parsedUrl;
        try {
            parsedUrl = new URL(targetUrlStr);
        } catch (e) {
            return reject(new Error(`Invalid target URL: ${targetUrlStr}`));
        }
        
        const isHttps = parsedUrl.protocol === 'https:';
        const client = isHttps ? https : http;
        
        const authHeader = 'Basic ' + Buffer.from(`${config.email}:${config.password}`).toString('base64');
        
        const options = {
            method: method.toUpperCase(),
            hostname: parsedUrl.hostname,
            port: parsedUrl.port || (isHttps ? 443 : 80),
            path: parsedUrl.pathname + parsedUrl.search,
            headers: {
                'Authorization': authHeader,
                'Accept': 'application/json',
                'User-Agent': 'Liferay-Demo-Agents-Proxy'
            }
        };
        if (isHttps) {
            Object.assign(options, tlsOptions(parsedUrl.hostname));
        }
        
        let bodyData = null;
        if (payload) {
            bodyData = typeof payload === 'string' ? payload : JSON.stringify(payload);
            options.headers['Content-Type'] = 'application/json';
            options.headers['Content-Length'] = Buffer.byteLength(bodyData);
        }
        
        const req = client.request(options, (res) => {
            let data = '';
            res.on('data', (chunk) => { data += chunk; });
            res.on('end', () => {
                if (res.statusCode >= 200 && res.statusCode < 300) {
                    try {
                        resolve(JSON.parse(data));
                    } catch (e) {
                        resolve({ rawText: data, message: "Response was not JSON" });
                    }
                } else {
                    reject(new Error(`Liferay returned HTTP ${res.statusCode}: ${data}`));
                }
            });
        });
        
        req.on('error', (e) => {
            if (CERTIFICATE_ERRORS.has(e.code)) {
                return reject(new Error(`The certificate of ${parsedUrl.hostname} could not be verified (${e.code}). LDA checks certificates against the system's CAs, and those of the local LDM project's host (meta host_name) also against mkcert's root CA. Check that LIFERAY_HOST in .env is the LDM project's URL.`));
            }
            reject(new Error(`Failed to connect to Liferay at ${config.host}. Ensure LDM containers are running and healthy. Details: ${e.message}`));
        });
        
        if (bodyData) {
            req.write(bodyData);
        }
        req.end();
    });
}

// 4. Stdio Model Context Protocol (MCP) JSON-RPC Server
// The plugin's version, from its manifest (the Claude Code plugin's or the Gemini CLI extension's; both ship)
function pluginVersion(root = __dirname) {
    for (const manifest of [path.join(root, '.claude-plugin', 'plugin.json'), path.join(root, 'gemini-extension.json')]) {
        try {
            const version = JSON.parse(fs.readFileSync(manifest, 'utf8')).version;
            if (typeof version === 'string' && version) return version;
        } catch (e) {
            // missing or unreadable: try the next manifest
        }
    }
    return 'unknown';
}

const HTTP_METHODS = ['GET', 'POST', 'PUT', 'DELETE', 'PATCH'];

let buffer = '';

function startServer() {
    // Decode as one UTF-8 stream: a character split between two chunks must not turn into replacement characters
    process.stdin.setEncoding('utf8');
    process.stdin.on('data', (chunk) => {
        buffer += chunk;
        let lineEndIndex;

        while ((lineEndIndex = buffer.indexOf('\n')) !== -1) {
            const line = buffer.slice(0, lineEndIndex).trim();
            buffer = buffer.slice(lineEndIndex + 1);

            if (line) {
                handleRequest(line);
            }
        }
    });
}

function sendResponse(id, result, error = null) {
    const response = { jsonrpc: '2.0', id };
    if (error) {
        response.error = error;
    } else {
        response.result = result;
    }
    process.stdout.write(JSON.stringify(response) + '\n');
}

function toolText(res) {
    return { content: [{ type: 'text', text: JSON.stringify(res, null, 2) }] };
}

function toolError(message) {
    // A tool error goes back to the model as a result, so it can correct the call
    return { isError: true, content: [{ type: 'text', text: `Error calling Liferay tool: ${message}` }] };
}

// The endpoint path argument, or throws with a message that names the argument
function endpointPathOf(args) {
    const endpointPath = args.endpointPath;
    if (typeof endpointPath !== 'string' || !endpointPath.trim()) {
        throw new Error("argument 'endpointPath' is required: a Liferay path such as '/o/headless-delivery/v1.0/openapi.json'");
    }
    return endpointPath.trim();
}

async function callTool(params) {
    const name = params.name;
    const args = params.arguments && typeof params.arguments === 'object' ? params.arguments : {};
    const config = getLiferayConfig();
    try {
        if (name === 'liferay_get_openapis') {
            return toolText(await makeHttpRequest(config, '/o/api', 'GET'));
        }
        if (name === 'liferay_get_openapi') {
            return toolText(await makeHttpRequest(config, endpointPathOf(args), 'GET'));
        }
        // liferay_call_http_endpoint
        const endpointPath = endpointPathOf(args);
        const httpMethod = typeof args.method === 'string' ? args.method.toUpperCase() : '';
        if (!HTTP_METHODS.includes(httpMethod)) {
            throw new Error(`argument 'method' must be one of ${HTTP_METHODS.join(', ')}`);
        }
        return toolText(await makeHttpRequest(config, endpointPath, httpMethod, args.payload));
    } catch (err) {
        return toolError(err.message);
    }
}

async function handleRequest(line) {
    let req;
    try {
        req = JSON.parse(line);
    } catch (e) {
        sendResponse(null, null, { code: -32700, message: 'Parse error' });
        return;
    }
    if (!req || typeof req !== 'object' || Array.isArray(req) || typeof req.method !== 'string') {
        // Not a request object (batches are not used by MCP)
        sendResponse(req && typeof req === 'object' && 'id' in req ? req.id : null, null, { code: -32600, message: 'Invalid Request' });
        return;
    }

    const { method, id } = req;
    const params = req.params && typeof req.params === 'object' ? req.params : {};
    // A notification (no id) is never answered, whatever its method
    const reply = (result, error) => {
        if (id !== undefined) sendResponse(id, result, error);
    };

    try {
        if (method === 'initialize') {
            reply({
                protocolVersion: '2024-11-05',
                capabilities: { tools: {} },
                serverInfo: { name: 'liferay-demo-agents-proxy', version: pluginVersion() }
            });
            return;
        }

        if (method.startsWith('notifications/')) {
            return;
        }

        if (method === 'ping') {
            reply({});
            return;
        }

        if (method === 'tools/list') {
            reply({
                tools: [
                    {
                        name: 'liferay_get_openapis',
                        description: 'Queries Liferay\'s central headless API directory and returns all available services, categories, and their endpoints.',
                        inputSchema: {
                            type: 'object',
                            properties: {},
                            required: []
                        }
                    },
                    {
                        name: 'liferay_get_openapi',
                        description: 'Fetches the complete OpenAPI JSON schema for a specific Liferay REST service endpoint (e.g. \'/o/headless-delivery/v1.0/openapi.json\'). Useful to discover schemas and properties.',
                        inputSchema: {
                            type: 'object',
                            properties: {
                                endpointPath: {
                                    type: 'string',
                                    description: 'The exact endpoint OpenAPI path suffix (e.g., \'/o/headless-delivery/v1.0/openapi.json\').'
                                }
                            },
                            required: ['endpointPath']
                        }
                    },
                    {
                        name: 'liferay_call_http_endpoint',
                        description: 'Executes a standard HTTP request (GET, POST, PUT, DELETE, PATCH) against a specific Liferay REST endpoint with an optional JSON payload. Enables full dynamic control of Liferay resources (like creating/updating pages or schema mappings).',
                        inputSchema: {
                            type: 'object',
                            properties: {
                                endpointPath: {
                                    type: 'string',
                                    description: 'The target Liferay REST endpoint URL path suffix (e.g., \'/o/headless-delivery/v1.0/sites/{siteId}/site-pages\').'
                                },
                                method: {
                                    type: 'string',
                                    enum: HTTP_METHODS,
                                    description: 'The HTTP method to execute.'
                                },
                                payload: {
                                    type: 'object',
                                    description: 'An optional JSON object mapping to the request body payload.'
                                }
                            },
                            required: ['endpointPath', 'method']
                        }
                    }
                ]
            });
            return;
        }

        if (method === 'tools/call') {
            if (typeof params.name !== 'string' || !TOOL_NAMES.includes(params.name)) {
                reply(null, { code: -32602, message: `Unknown tool: ${params.name}` });
                return;
            }
            reply(await callTool(params));
            return;
        }

        reply(null, { code: -32601, message: `Method not found: ${method}` });
    } catch (err) {
        // Never let one message take the proxy down for the rest of the session
        reply(null, { code: -32603, message: `Internal error: ${err.message}` });
    }
}

const TOOL_NAMES = ['liferay_get_openapis', 'liferay_get_openapi', 'liferay_call_http_endpoint'];

if (require.main === module) {
    startServer();
}

module.exports = { mkcertCaRootCandidates, mkcertCaFile, localHosts, isLocalHost, tlsOptions, hostProblem, getLiferayConfig, makeHttpRequest, pluginVersion };
