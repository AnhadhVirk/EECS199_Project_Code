# Build fixes

## 30 November 2026: unresolved python-pymavlink rosdep key

The pinned Clover package.xml declares `python-pymavlink` as an execution dependency. The build failed because rosdep could not resolve that key. Its detached-HEAD notice is normal for a pinned Git checkout.

Changed `kit/linux/install_dependencies.sh`:

- Explicitly install `pymavlink==2.4.41` with Python 3 before rosdep.
- Skip only `python-pymavlink` using rosdep's `--skip-keys` option; all other dependency failures remain fatal.
- Retain the pymavlink pin in the shared pip constraints so later dependency installs cannot silently change it.
- Verify MAVLink Python imports after installing the rest of the dependencies.

Validation: shell syntax check; actual installation in an isolated Linux Python 3.8.20 environment; imports of mavutil and the MAVLink 2 common dialect; PX4 heartbeat encode/decode round-trip. A full Ubuntu 20.04 Docker build was not available here, so later build stages remain unverified.

To apply without disturbing local .env or other edits, extract the updated ZIP elsewhere and copy ONLY `kit/linux/install_dependencies.sh` over the corresponding file in your existing kit. From your kit root in Windows PowerShell, rerun:

```powershell
.\windows\Build-Publish.ps1 -Repository anhadhv/clover-suite -Tag v2 -Target sim -Push
```

Use `-Target all` instead if you also want the previously unattempted train and tgrpo images built/published after sim succeeds. No Docker cache prune or `--no-cache` is needed. Docker will rerun the changed install layer; a failed RUN does not retain partially installed apt packages as a completed cache layer.

## 30 November 2026: pip cannot uninstall distro Empy 3.3.2

Ubuntu's python3-empy uses distutils metadata, so pip cannot safely uninstall it while satisfying the kit's `empy==3.3.4` constraint. The installer now places a pinned pure-Python Empy overlay in the normal pip location before installing PX4/Clover requirements:

```bash
python3 -m pip install --no-cache-dir --ignore-installed --no-deps 'empy==3.3.4'
python3 -c 'import em; assert em.__version__ == "3.3.4", (em.__version__, em.__file__)'
```

On this Ubuntu image pip's `/usr/local` location takes priority over apt's `/usr/lib` package location. The apt package is not removed. The flag is limited to Empy, rather than applied to all dependencies. The installer checks the imported version again after the rest of the Python packages are installed. Keep pip 24.0: its newer-version notice is not the failure and upgrading it can break the legacy PX4 requirements parsing.

Validation: reproduced the exact distutils-uninstall failure with actual Empy 3.3.2, Python 3.8.20 and pip 24.0 in an isolated environment with distinct system/pip search paths; installed the overlay; verified Empy 3.3.4 template expansion and confirmed subsequent normal pip installation recognizes the requirement as satisfied. This models package-path precedence; it is not a full Ubuntu Docker build. Shell syntax also passed.

Copy the updated `kit/linux/install_dependencies.sh` into your existing kit and rerun the same build command. The earlier pymavlink fix is retained. There is no need to clear Docker's cache.
