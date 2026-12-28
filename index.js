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
// When the CA cannot be found, a call to the LDM host fails with a message that says how to fix it: it is never made
// without verification (#625).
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

// { file: mkcert's root CA or null, folders: the folders searched for it, in order }
let cachedCaSearch;
function mkcertCaSearch() {
    if (cachedCaSearch !== undefined) return cachedCaSearch;
    const folders = mkcertCaRootCandidates();
    try {
        const caroot = execFileSync('mkcert', ['-CAROOT'], { encoding: 'utf8', timeout: 10000, stdio: ['ignore', 'pipe', 'ignore'] }).trim();
        if (caroot && !folders.includes(caroot)) folders.push(caroot);
    } catch (e) {
        // mkcert is not on the PATH: the default folders are all there is
    }
    const found = folders.map((folder) => path.join(folder, 'rootCA.pem')).find((file) => fs.existsSync(file));
    cachedCaSearch = { file: found || null, folders };
    return cachedCaSearch;
}

function mkcertCaFile() {
    return mkcertCaSearch().file;
}

// The message for a call to the LDM host while mkcert's root CA can't be found; lib/lda/tls.py says the same.
function missingCaError(hostname, folders) {
    const searched = folders.length ? folders.join(', ') : 'none (CAROOT is not set and mkcert is not on the PATH)';
    return `mkcert's root CA (rootCA.pem) was not found, so the certificate of the local LDM host ${hostname} can't be verified, and LDA doesn't call it unverified. Searched: ${searched}. Fix: run 'mkcert -install' (it creates the CA and trusts it; it needs administrator rights), or set the environment variable CAROOT to the folder that holds rootCA.pem, then restart the session.`;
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

// Extra https.request options for a host: none for other hosts, mkcert's CA for the LDM host. Throws when the LDM
// host's CA can't be found (#625).
function tlsOptions(hostname, { hosts, caFile } = {}) {
    if (!isLocalHost(hostname, hosts || localHosts())) return {};
    const search = caFile !== undefined ? { file: caFile, folders: [] } : mkcertCaSearch();
    const file = search.file;
    if (!file) throw new Error(missingCaError(hostname, search.folders));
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

// 3. Pure Node.js HTTP/HTTPS Client (zero-dependency, Basic Auth, the host guard and TLS as above)
// Resolves {status, headers, body} for any answer Liferay gives; rejects only when no answer comes: no .env, the
// host guard refuses, the certificate fails or the connection fails.
function rawRequest(config, endpointPath, method = 'GET', payload = null, extraHeaders = {}) {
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
        const options = {
            method: method.toUpperCase(),
            hostname: parsedUrl.hostname,
            port: parsedUrl.port || (isHttps ? 443 : 80),
            path: parsedUrl.pathname + parsedUrl.search,
            headers: {
                'Authorization': 'Basic ' + Buffer.from(`${config.email}:${config.password}`).toString('base64'),
                'Accept': 'application/json',
                'User-Agent': 'Liferay-Demo-Agents-Proxy',
                ...extraHeaders
            }
        };
        if (isHttps) {
            try {
                Object.assign(options, tlsOptions(parsedUrl.hostname));
            } catch (e) {
                return reject(e); // no CA for the LDM host: nothing is sent (#625)
            }
        }

        let bodyData = null;
        if (payload !== null && payload !== undefined) {
            bodyData = typeof payload === 'string' ? payload : JSON.stringify(payload);
            options.headers['Content-Type'] = 'application/json';
            options.headers['Content-Length'] = Buffer.byteLength(bodyData);
        }

        const req = client.request(options, (res) => {
            const chunks = [];
            res.on('data', (chunk) => chunks.push(chunk));
            res.on('end', () => resolve({ status: res.statusCode, headers: res.headers, body: Buffer.concat(chunks).toString('utf8') }));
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

// A REST call that resolves the parsed JSON answer (or its text) and rejects on an HTTP error
async function makeHttpRequest(config, endpointPath, method = 'GET', payload = null) {
    const res = await rawRequest(config, endpointPath, method, payload);
    if (res.status < 200 || res.status >= 300) {
        throw new Error(`Liferay returned HTTP ${res.status}: ${res.body}`);
    }
    try {
        return JSON.parse(res.body);
    } catch (e) {
        return { rawText: res.body, message: 'Response was not JSON' };
    }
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

// The proxy forwards every MCP message to Liferay's MCP server and writes its answers back (#492). It adds what
// only it can do: the login and host from .env, read at every message (so a refreshed .env needs no restart), the
// host guard and TLS above, and refusing messages that are not JSON-RPC requests before they leave the machine.
const MCP_PATH = '/o/mcp';
const mcpSession = { protocolVersion: null, sessionId: null };

// The MCP server of the 2026.Q1 LTS, the one release LDA supports from before the current server (2026.Q3), offers
// exactly these tools. They call Liferay's REST API through the public host name, which an LDM container resolves
// to itself, where nothing listens on that port: every call fails (verified on 2026.Q1.15). The proxy recognizes that
// server by these tool names, not by the release, offers no tools there and says why; agents use the skill scripts
// (#492). A server with other tools, such as the one a later LTS ships, is forwarded as usual.
const EARLIER_SERVER_TOOLS = new Set(['get-openapis', 'get-openapi', 'call-http-endpoint']);
const EARLIER_SERVER_PROBLEM = "This Liferay version (2026.Q1 LTS) has the earlier MCP server, whose tools cannot reach " +
    'Liferay from inside an LDM container, so the Liferay API proxy offers no tools here. Use the skill scripts instead.';

// Drops the earlier server's tools from a tools/list result; true when it was the earlier server
function dropEarlierServerTools(result) {
    if (!result || !Array.isArray(result.tools)) return false;
    const kept = result.tools.filter((tool) => !(tool && EARLIER_SERVER_TOOLS.has(tool.name)));
    const earlier = kept.length < result.tools.length;
    result.tools = kept;
    return earlier;
}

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

function writeMessage(message) {
    process.stdout.write(JSON.stringify(message) + '\n');
}

function sendResponse(id, result, error = null) {
    const response = { jsonrpc: '2.0', id };
    if (error) {
        response.error = error;
    } else {
        response.result = result;
    }
    writeMessage(response);
}

// The JSON-RPC messages in an answer of the MCP server: a JSON body (one message or a batch) or an SSE stream
function messagesOf(res) {
    const type = String(res.headers['content-type'] || '').toLowerCase();
    const body = res.body || '';
    if (!body.trim()) return [];
    if (type.includes('text/event-stream')) {
        const messages = [];
        for (const event of body.split(/\r?\n\r?\n/)) {
            const data = event.split(/\r?\n/).filter((l) => l.startsWith('data:')).map((l) => l.slice(5).replace(/^ /, '')).join('\n');
            if (data.trim()) messages.push(JSON.parse(data));
        }
        return messages;
    }
    const parsed = JSON.parse(body);
    return Array.isArray(parsed) ? parsed : [parsed];
}

// Why the MCP server gave no JSON-RPC answer, for the person and the model
function httpProblem(res, host) {
    if (res.status === 404) {
        return `Liferay's MCP server does not answer at ${host}${MCP_PATH} (HTTP 404): it is switched off. Run the preflight ` +
            `(scripts/preflight.py), which names the fix.`;
    }
    if (res.status === 401 || res.status === 403) {
        return `Liferay's MCP server refused the login in .env (HTTP ${res.status}). /lda:resume refreshes the agent admin's credentials.`;
    }
    return `Liferay's MCP server answered HTTP ${res.status}: ${String(res.body || '').slice(0, 500)}`;
}

// Answers a request that could not reach the MCP server; a tool call gets a tool error the model can read
function replyFailure(req, message) {
    if (req.id === undefined) return;  // a notification is never answered
    if (req.method === 'tools/call') {
        sendResponse(req.id, { isError: true, content: [{ type: 'text', text: `Error calling Liferay tool: ${message}` }] });
    } else {
        sendResponse(req.id, null, { code: -32603, message });
    }
}

async function forward(req, config = getLiferayConfig()) {
    if (req.method === 'tools/call' && req.params && EARLIER_SERVER_TOOLS.has(req.params.name)) {
        replyFailure(req, EARLIER_SERVER_PROBLEM);
        return;
    }
    const headers = { 'Accept': 'application/json, text/event-stream' };
    if (mcpSession.protocolVersion && req.method !== 'initialize') headers['MCP-Protocol-Version'] = mcpSession.protocolVersion;
    if (mcpSession.sessionId) headers['Mcp-Session-Id'] = mcpSession.sessionId;
    let res;
    try {
        res = await rawRequest(config, MCP_PATH, 'POST', req, headers);
    } catch (err) {
        replyFailure(req, err.message);
        return;
    }
    if (res.headers['mcp-session-id']) mcpSession.sessionId = res.headers['mcp-session-id'];
    let messages;
    try {
        messages = messagesOf(res);
    } catch (e) {
        replyFailure(req, httpProblem(res, config.host));
        return;
    }
    if (!messages.length) {
        if (res.status >= 400) replyFailure(req, httpProblem(res, config.host));
        return;  // 202 for a notification
    }
    for (const message of messages) {
        if (req.method === 'initialize' && message && message.id === req.id && message.result) {
            mcpSession.protocolVersion = message.result.protocolVersion || null;
            // Name the proxy and the plugin's version; keep Liferay's server in the version for diagnosis
            const upstream = message.result.serverInfo || {};
            message.result.serverInfo = {
                name: 'liferay-demo-agents-proxy',
                version: `${pluginVersion()} (${upstream.name || 'Liferay MCP server'} ${upstream.version || ''})`.replace(/ \)$/, ')')
            };
        }
        if (req.method === 'tools/list' && message && message.id === req.id && dropEarlierServerTools(message.result)) {
            process.stderr.write(`liferay-demo-agents-proxy: ${EARLIER_SERVER_PROBLEM}\n`);
        }
        writeMessage(message);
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
    try {
        await forward(req);
    } catch (err) {
        // Never let one message take the proxy down for the rest of the session
        replyFailure(req, `Internal error: ${err.message}`);
    }
}

if (require.main === module) {
    startServer();
}

module.exports = { mkcertCaRootCandidates, mkcertCaSearch, mkcertCaFile, missingCaError, localHosts, isLocalHost, tlsOptions, hostProblem, getLiferayConfig, rawRequest, makeHttpRequest, pluginVersion, messagesOf, dropEarlierServerTools, EARLIER_SERVER_TOOLS };
