#!/usr/bin/env python3
import os
import sys
import json
import re

def lint_fragment(fragment_dir):
    """Lints Liferay Page Fragment deliverables for syntax, structure, and CSS scoping compliance."""
    print(f"\n[LINTER] Auditing Page Fragment deliverables in: {fragment_dir}")
    
    # 1. Verify mandatory files exist
    mandatory_files = {
        "fragment.json": "fragment.json",
        "configuration.json": "configuration.json",
        "index.html": "index.html",
        "index.css": "index.css",
        "index.js": "index.js"
    }
    
    for label, filename in mandatory_files.items():
        path = os.path.join(fragment_dir, filename)
        if not os.path.exists(path):
            print(f"Error: Mandatory Page Fragment file '{filename}' is missing.")
            return False
            
    # 2. Parse descriptors as valid JSON
    try:
        with open(os.path.join(fragment_dir, "fragment.json"), "r", encoding="utf-8") as f:
            frag_data = json.load(f)
        if "cssPath" not in frag_data or "configurationPath" not in frag_data:
            print("Error: 'fragment.json' is missing mandatory metadata keys ('cssPath' or 'configurationPath').")
            return False
    except Exception as e:
        print(f"Error: Failed to parse 'fragment.json' as valid JSON: {e}")
        return False
        
    try:
        with open(os.path.join(fragment_dir, "configuration.json"), "r", encoding="utf-8") as f:
            json.load(f)
    except Exception as e:
        print(f"Error: Failed to parse 'configuration.json' as valid JSON: {e}")
        return False
        
    # 3. Check index.css for strict CSS namespacing and unbalanced braces
    css_path = os.path.join(fragment_dir, "index.css")
    try:
        with open(css_path, "r", encoding="utf-8") as f:
            css_content = f.read()
            
        open_braces = css_content.count("{")
        close_braces = css_content.count("}")
        
        if open_braces != close_braces:
            print(f"Error: Syntax Error in 'index.css'. Braces are unbalanced! Found {open_braces} open braces '{{' and {close_braces} close braces '}}'.")
            return False
            
        # Strip comments to perform clean selector parsing
        clean_css = re.sub(r"/\*.*?\*/", "", css_content, flags=re.DOTALL)
        
        # Split into individual rules and extract selectors
        rules = clean_css.split("{")
        errors = []
        for i, rule in enumerate(rules[:-1]):
            # Get the selector (the text before the opening brace)
            selector = rule.split("}")[-1].strip()
            if selector and not selector.startswith("@"): # Skip media queries
                # Split multiple selectors grouped by comma (e.g. h1, h2, .my-class)
                sub_selectors = [s.strip() for s in selector.split(",")]
                for sel in sub_selectors:
                    # Best Practice Check: Direct element-level styling leaks
                    # Match selectors that start with a raw tag name instead of a class, ID, or attribute
                    # e.g., "button", "div", "h1" vs ".my-card button" or "#my-id"
                    if re.match(r"^[a-zA-Z0-9]+(?:\s|:|$)", sel):
                        errors.append(f"Best Practice Violation: Un-scoped element selector '{sel}' found in index.css. All styling rules MUST be strictly namespaced under a unique dot-prefixed wrapper class (e.g. '.my-fragment-class {sel}') to prevent global workspace leaks.")
                        
        if errors:
            print("\n".join(errors))
            return False
            
    except Exception as e:
        print(f"Error: Failed to read index.css: {e}")
        return False
        
    # 4. Check index.js syntax (braces balance)
    js_path = os.path.join(fragment_dir, "index.js")
    try:
        with open(js_path, "r", encoding="utf-8") as f:
            js_content = f.read()
            
        open_js_braces = js_content.count("{")
        close_js_braces = js_content.count("}")
        
        if open_js_braces != close_js_braces:
            print(f"Error: Syntax Error in 'index.js'. Braces are unbalanced! Found {open_js_braces} open braces '{{' and {close_js_braces} close braces '}}'.")
            return False
    except Exception as e:
        print(f"Error: Failed to read index.js: {e}")
        return False
        
    print("[SUCCESS] Page Fragment deliverables passed syntax, structure, and CSS scoping checks.")
    return True

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python lint_fragment.py <fragment_directory>")
        sys.exit(1)
    success = lint_fragment(sys.argv[1])
    sys.exit(0 if success else 1)
