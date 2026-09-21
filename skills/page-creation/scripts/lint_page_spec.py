#!/usr/bin/env python3
import os
import sys
import re

def lint_page_spec(spec_path):
    """Lints Liferay Page Assembly specifications for ERC compliance and mandatory structure."""
    print(f"\n[LINTER] Auditing Page Assembly Specification at: {spec_path}")
    
    if not os.path.exists(spec_path):
        print(f"Error: Specification file is missing.")
        return False
        
    try:
        with open(spec_path, "r", encoding="utf-8") as f:
            content = f.read()
            
        # Check 1: Front-matter ID checks
        if "id: SPEC-" not in content:
            print("Error: Missing or invalid Front-matter ID. Must begin with 'id: SPEC-'.")
            return False
        if "type: page-assembly" not in content:
            print("Error: Invalid specification type. Must be 'type: page-assembly'.")
            return False
            
        # Check 2: Mandatory Section Headers
        mandatory_headers = [
            "## 1. Environment & Target Inputs",
            "## 2. Master Page Template Layout",
            "## 3. Content Pages Hierarchy & Sequences",
            "## 4. Dynamic B2B Collections Wiring"
        ]
        
        for header in mandatory_headers:
            if header not in content:
                print(f"Error: Mandatory section header '{header}' is missing.")
                return False
                
        # Check 3: ERC Compliance & Human-Readable Pairing
        # Ensure the spec defines ERCs for Site, Space, and Layouts
        env_lines = ""
        in_env_section = False
        for line in content.splitlines():
            if "## 1. Environment" in line:
                in_env_section = True
            elif "## 2. Master" in line:
                in_env_section = False
            if in_env_section:
                env_lines += line + "\n"
                
        # Verify ERC keys exist in environment
        erc_matches = re.findall(r"ERC:\s*(\[[^\]]+\]|\S+)", env_lines)
        if not erc_matches:
            print("Error: Specification does not define any stable External Reference Codes (ERCs) in the environment section.")
            return False
            
        # Verify Human-readable Name alongside ERC
        name_matches = re.findall(r"Name:\s*(\[[^\]]+\]|\S+)", env_lines)
        if len(name_matches) < len(erc_matches):
            print("Best Practice Violation: Specification has missing paired Human-Readable Site/Space Names alongside ERCs.")
            return False
            
    except Exception as e:
        print(f"Error: Failed to read specification file: {e}")
        return False
        
    print("[SUCCESS] Page Assembly Specification passed syntax, structure, and ERC compliance checks.")
    return True

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python lint_page_spec.py <specification_file_path>")
        sys.exit(1)
    success = lint_page_spec(sys.argv[1])
    sys.exit(0 if success else 1)
