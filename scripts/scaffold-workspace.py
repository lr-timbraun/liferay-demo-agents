#!/usr/bin/env python3
import os
import sys
import argparse
import shutil

# Locate the extension's shared library (lib/lda) from wherever this script lives
from pathlib import Path
sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import ldm

def enable_mcp_flag():
    """Ensures feature.flag.LPD-63311=true is set in portal-ext.properties."""
    properties_dir = './files'
    properties_path = './files/portal-ext.properties'
    flag = 'feature.flag.LPD-63311=true'
    
    os.makedirs(properties_dir, exist_ok=True)
    
    content = []
    has_flag = False
    
    if os.path.exists(properties_path):
        with open(properties_path, 'r', encoding='utf-8') as f:
            for line in f:
                if line.strip().startswith('feature.flag.LPD-63311'):
                    content.append(f"{flag}\n")
                    has_flag = True
                else:
                    content.append(line)
                    
    if not has_flag:
        # Append to file
        content.append(f"\n# Enable Liferay Model Context Protocol (MCP) Server\n{flag}\n")
        
    with open(properties_path, 'w', encoding='utf-8') as f:
        f.writelines(content)
    print(f"Verified and enabled Liferay MCP Server flag in {properties_path}")

def update_gitignore(file_path, exclusions):
    """Safely appends exclusions to a gitignore file without duplicating lines."""
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    existing_lines = set()
    
    if os.path.exists(file_path):
        with open(file_path, 'r', encoding='utf-8') as f:
            for line in f:
                existing_lines.add(line.strip())
                
    append_lines = []
    for exc in exclusions:
        if exc.strip() and exc.strip() not in existing_lines:
            append_lines.append(f"{exc}\n")
            
    if append_lines:
        with open(file_path, 'a', encoding='utf-8') as f:
            if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
                f.write("\n")
            f.writelines(append_lines)
        print(f"Appended missing exclusions to {file_path}")

def create_workspace_context_files(extension_dir):
    """Generates the workspace root ORCHESTRATOR.md enforcing strict Orchestrator-Delegator boundaries,
    the SWARM_REGISTRY.md it imports, and the CLAUDE.md and GEMINI.md context files that import it."""
    orchestrator_path = './ORCHESTRATOR.md'
    if not os.path.exists(orchestrator_path):
        template_path = os.path.join(extension_dir, 'templates', 'ORCHESTRATOR.template.md')
        if os.path.exists(template_path):
            with open(template_path, 'r', encoding='utf-8') as f:
                content = f.read()
            with open(orchestrator_path, 'w', encoding='utf-8') as f:
                f.write(content)
            print(f"Created workspace template {orchestrator_path}")

    # The registry and the per-CLI orchestrator addenda belong to the extension, so they are refreshed on every run
    shutil.copyfile(os.path.join(extension_dir, 'templates', 'SWARM_REGISTRY.md'), './SWARM_REGISTRY.md')
    print("Refreshed workspace swarm registry ./SWARM_REGISTRY.md")

    for cli, context_path in [('claude', './CLAUDE.md'), ('gemini', './GEMINI.md')]:
        addendum = f'ORCHESTRATOR.{cli}.md'
        shutil.copyfile(os.path.join(extension_dir, 'templates', addendum), f'./{addendum}')
        print(f"Refreshed workspace orchestrator addendum ./{addendum}")
        content = f"@ORCHESTRATOR.md\n@{addendum}\n"
        if os.path.exists(context_path):
            with open(context_path, 'r', encoding='utf-8') as f:
                current = f.read()
            lines = current.splitlines()
            if f"@{addendum}" in (line.strip() for line in lines):
                continue
            # Context files from earlier versions import only ORCHESTRATOR.md: add the addendum right after it
            # and keep everything else the user wrote
            if "@ORCHESTRATOR.md" in (line.strip() for line in lines):
                index = next(i for i, line in enumerate(lines) if line.strip() == "@ORCHESTRATOR.md")
                content = "\n".join(lines[:index + 1] + [f"@{addendum}"] + lines[index + 1:]) + "\n"
            else:
                content = current.rstrip("\n") + f"\n@ORCHESTRATOR.md\n@{addendum}\n"
        with open(context_path, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"Wrote workspace context file {context_path}")

def main():
    parser = argparse.ArgumentParser(description="LDA Workspace Scaffolding and Environment Config Orchestrator.")
    parser.add_argument('--mode', choices=['init', 'activate'], required=True, help="Orchestration mode")
    parser.add_argument('--host', help="Liferay Host URL (only required for init mode)")
    
    args = parser.parse_args()
    
    # 1. Resolve LDM meta configurations dynamically
    meta = ldm.read_meta()
    admin_email, admin_password = ldm.get_default_admin(meta)
    
    # Resolve host based on mode (LDA always runs Liferay over SSL)
    if args.mode == 'init':
        if not args.host:
            print("Error: --host parameter is required for init mode.")
            sys.exit(1)
        host = ldm.https_host(args.host)
    else: # activate
        host = ldm.get_host(meta)
    print(f"Resolved LIFERAY_HOST: {host}")
        
    # 2. Enable LPD-63311 MCP Server Feature Flag
    enable_mcp_flag()
    
    # 3. Print resolved administrator credentials
    print(f"Resolved default admin credentials from LDM meta: {admin_email}")
    
    # 4. Scaffold Folders (Created inside ./liferay so they are version-controlled and shared)
    os.makedirs('./liferay/specs/objects', exist_ok=True)
    os.makedirs('./liferay/specs/fragments', exist_ok=True)
    os.makedirs('./liferay/specs/client-extensions', exist_ok=True)
    os.makedirs('./liferay/specs/stylebooks', exist_ok=True)
    os.makedirs('./liferay/specs/pages', exist_ok=True)
    os.makedirs('./liferay/specs/workflows', exist_ok=True)
    os.makedirs('./liferay/input', exist_ok=True)
    os.makedirs('./liferay/feedback', exist_ok=True)
    
    # Resolve global extension root directory
    extension_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    create_workspace_context_files(extension_dir)
    
    # 5. Git Exclusions Setup
    ai_exclusions = [
        "# AI & Agent Workspace Configurations",
        ".env",
        "scripts/",
        "dist/",
        ".claude/",
        ".cursor/",
        ".gemini/",
        ".github/",
        ".windsurf/",
        ".workspace-rules/"
    ]
    
    # Only update ./liferay/.gitignore, as the root directory is not versioned
    update_gitignore('./liferay/.gitignore', ai_exclusions)
    
    # 6. Generate local .env File (Only if missing to protect custom configurations on resume)
    env_path = './.env'
    if not os.path.exists(env_path):
        env_content = f"""LIFERAY_HOST={host}
LIFERAY_ADMIN_EMAIL_ADDRESS={admin_email}
LIFERAY_ADMIN_PASSWORD={admin_password}
"""
        with open(env_path, 'w', encoding='utf-8') as f:
            f.write(env_content)
        print(f"Successfully generated local configuration file {env_path}")
    else:
        print(f"Local configuration file {env_path} already exists. Skipping generation to protect your active settings.")
    
    print("Workspace Scaffolding and Scaffolding Orchestration Complete!")

if __name__ == '__main__':
    main()
