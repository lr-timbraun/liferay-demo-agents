# Guide: Client Extension Deployment in LDM

How `deploy-client-extensions.py` compiles and hot-deploys client extensions in a local Liferay Docker Manager (LDM) workspace. Run it from the workspace root with the `ldm-sysadmin` skill's directory as `<skill_dir>`.

## Client Extensions Deployer (`deploy-client-extensions.py`)
This script automates compiling, packaging, and hot-deploying Client Extensions directly inside LDM container stacks.

*   **Location:** `<skill_dir>/scripts/deploy-client-extensions.py`
*   **Execution Command:**
    ```bash
    python <skill_dir>/scripts/deploy-client-extensions.py
    ```
*   **Actions Performed:**
    1. Scan `./liferay/client-extensions/` for folders containing `client-extension.yaml`.
    2. Trigger Liferay's native Gradle wrapper build (`gradlew clean build`) inside `./liferay/` to compile Node/React assets and bundle them into 100% compliant LUFFA archives.
    3. Dynamically search each extension subproject's `build/` folder for the compiled `.zip` file.
    4. Copy the found, Gradle-built ZIP files into LDM's root hot-deploy path: `./client-extensions/`.
    5. Programmatically trigger `ldm deploy` to synchronize built assets and refresh the active container stack!
