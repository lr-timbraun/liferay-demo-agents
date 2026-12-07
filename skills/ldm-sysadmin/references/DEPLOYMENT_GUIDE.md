# Guide: Packaging and Deploying Client Extensions in LDM

How a client extension project is laid out, built, packaged, deployed into a local Liferay Docker Manager (LDM) workspace and verified. This is the shared reference for every client extension skill (`create-custom-element`, `global-css-creation`, `global-js-creation`, `liferay-microservices`). Each skill documents its own type; the rules here apply to all of them.

Sources: [Working with client extensions](https://learn.liferay.com/w/dxp/development/client-extensions/working-with-client-extensions), [Packaging client extensions](https://learn.liferay.com/w/dxp/development/client-extensions/packaging-client-extensions), [Client extension reference](https://learn.liferay.com/w/dxp/development/client-extensions/client-extension-reference), Liferay's sample workspace (`workspaces/liferay-sample-workspace` in liferay-portal), the workspace Gradle plugin source, and live checks on Liferay 2026.Q4 with LDM.

## Project layout

- One project per folder in `liferay/client-extensions/<project>/`, with one `client-extension.yaml`. The folder name is the project name; use lowercase letters, digits and `-`.
- Each top-level key of `client-extension.yaml` except `assemble` is one client extension entry, and the key is its **external reference code (ERC)**. Pages, master pages and data sets store that ERC. Renaming the key breaks everything that uses the extension.
- **Grouping:** a project may combine configuration types (OAuth applications, `instanceSettings`, `iframe`) with exactly one of these groups, never two:
  - frontend: `customElement`, `globalCSS`, `globalJS`, `jsImportMapsEntry`, `fdsCellRenderer`, `fdsFilter`, and others;
  - microservice: `objectAction`, `workflowAction`, `objectValidationRule`, `notificationType`, and others;
  - batch: `batch`, `siteInitializer`.
  A wrong mix fails the build.
- **One global resource per project:** with two `globalCSS` (or two `globalJS`) entries in one project, Liferay injects only the ERC that sorts first. Give each global CSS or JS file its own project.

## The `assemble` block

`assemble` is a top-level key, a sibling of the entries, never inside one. It lists what goes into the zip:

```yaml
assemble:
    -   from: assets          # source folder (or fromTask: a Gradle task whose output is included)
        hashify: global.css   # optional: give matching files a content hash in their name
        include: "**/*"       # optional glob or list of globs; default **/*
        into: static          # target folder in the zip; frontend files always go into static
```

- Frontend files must end up under `static/`. A `package.json` `build` script runs before `assemble`, so a bundler's output folder (for example `build/static` or `build/vite`) is the `from`.
- A missing or misnested `assemble` block doesn't fail the build: it shows only as `NO-SOURCE`, and the zip has no files.

## hashify and wildcard URLs

Content-hashed file names make browsers load the new file after every redeploy instead of a cached old one. Use them for every frontend file Liferay serves.

- `hashify` is a single string, a glob matched against the file name (not the path), within its own `assemble` entry. A matching `name.ext` becomes `name.<sha1>.ext`.
- In the entry, refer to the file with a wildcard: `url: global.*.css` (global CSS and JS), `urls: index.*.js` and `cssURLs: index.*.css` (custom elements).
- At build time, every frontend setting whose key contains `url` and whose value contains `*` is resolved against the files under `static/`. `*` doesn't cross `/`.
  - No match fails the build ("No paths matched the glob pattern").
  - More than one match becomes a list. For a single-valued `url`, that's an error: make the glob match exactly one file.
- Liferay serves the files at `/o/<project>/<file>`. After a redeploy the new hash answers and the old one is gone. Verified on 2026.Q4.

## The zip

`gradlew build` writes `liferay/client-extensions/<project>/dist/<project>.zip`. Its layout:

- at the root, one `<project>.client-extension-config.json`, generated from `client-extension.yaml`. Each entry is keyed `<configuration pid>~<ERC>` and holds `type`, `name`, `projectId` (the project name without `-`), `webContextPath` (`/<project>`), and `typeSettings` with the resolved file names;
- `static/` with the frontend files; `LCP.json`, `Dockerfile` and `WEB-INF/liferay-plugin-package.properties`.

Build zips only with Gradle; never pack them by hand. Liferay's hot deploy needs:

- a directory entry for every folder (`static/`, `WEB-INF/`); without them it fails with `NoSuchFileException`;
- forward slashes in every path, also on Windows.

The deploy helper checks both before it deploys.

## Deploying

| Kind | How | Container? |
|---|---|---|
| Frontend and configuration-only (custom elements, global CSS and JS) | The zip goes into LDM's hot deploy folder `<LDM project>/deploy/`. Liferay picks it up, moves it to `osgi/modules/` and serves the files itself. | No |
| Microservice | `deploy_microservice.py` in the liferay-microservices skill. LDM runs the service as a container. | Yes |

- Never copy a frontend zip into LDM's own `client-extensions/` folder or run `ldm deploy` for it. LDM would run it as a container and copy its older version back on `ldm run` and restore. The deploy helper removes such copies, and any zip placed directly in `osgi/client-extensions/`.
- Each client extension skill's own script deploys its type. `scripts/deploy-client-extensions.py` in this skill redeploys every frontend project at once (or the ones named): it builds them, checks each zip, hot-deploys it and verifies it. It skips microservice projects.
- Never copy files into the Liferay container (`docker cp`): LDM's mounted folders are the only way in.

The shared code is `lib/lda/client_extensions.py`: `build`, `zip_problems`, `read_config`, `hot_deploy`, `started_marker` and `wait_started`, `verify_assets`.

## Verifying

No headless endpoint lists client extensions. A deploy is verified as follows:

1. **Started:** Liferay logs `STARTED <projectId>_<version>` (for example `STARTED zzprobecss_7.4.13`), usually within 10 seconds of the drop. The helper counts that line before and after the deploy.
2. **Served:** every file a frontend entry names answers 200 at `/o/<project>/<file>`. Read the resolved file names from the built `*.client-extension-config.json`.
3. **Used:** where an extension takes effect is the owning skill's check. A custom element widget can be placed on a page, and a global CSS or JS file appears in the page HTML once it's attached to a master page.

Control Panel > Client Extensions shows the same entries in the UI.

## References between client extensions

Data set cell renderers and filters, and site initializers, refer to a client extension as `LXC:<ERC>`. Without the prefix, a data set filter reference is silently dropped. A custom element widget is named `…ClientExtensionEntryPortlet_<companyId>_LXC_<ERC>`. Microservice entries name their OAuth application with `oAuth2ApplicationExternalReferenceCode: <ERC>`.

## Deprecated

The Gradle property `dxp.lxc.liferay.com.virtualInstanceId` is deprecated; use `liferay.virtual.instance.id` in `gradle.properties`.
