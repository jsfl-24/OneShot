# OneShot launch

For browser development on Windows, run these commands from the repository root.
The uv extra supplies Node 24 and npm. npm runs the pinned pnpm version.

```powershell
uv sync --locked --extra frontend --extra dev
uv run --no-sync npx --yes pnpm@11.25.0 --dir frontend install --frozen-lockfile
uv run --no-sync npx --yes pnpm@11.25.0 --dir frontend dev
```

Open http://127.0.0.1:5173/ for the Vue project library. Vite forwards
`/api` requests to FastAPI at `127.0.0.1:8000` during development.
Use the [development launcher](../README.md#running-the-application) to start
the local stack. FastAPI serves the API and its interactive documentation.
The production build still needs an API connection before it can load projects.

For Windows desktop development, install the
[Tauri prerequisites](https://v2.tauri.app/start/prerequisites/) including
WebView2, Visual Studio Build Tools with Desktop development with C++ and
the Windows SDK, and stable Rust with the MSVC toolchain. Restart the shell.
Stop the standalone Vite server before running `pnpm tauri dev` because
Tauri starts Vite on the same fixed port. Check that the native window
shows the same project library. Keep the generated Cargo.lock for repeatable builds.

The following commands use pnpm from `frontend/`. With the uv setup above,
prefix each command with `uv run --no-sync npx --yes` and use
`pnpm@11.25.0` in place of `pnpm`.

| Check | Command |
| --- | --- |
| TypeScript and Vue | `pnpm typecheck` |
| Component tests | `pnpm test` |
| Browser production build with type check | `pnpm build` |
| Desktop build without installer | `pnpm tauri build --no-bundle` |
