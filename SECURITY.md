# Security Policy

## Supported Versions

Only the latest release of **Aura Studio** receives active security and bug-fix updates.

| Version | Supported |
| :--- | :--- |
| `2.4.x` | Yes |
| `< 2.4.0` | No (please update via Settings or GitHub Releases) |

## Reporting a Vulnerability

If you discover a security vulnerability in Aura Studio (such as unsafe elevation handling, plugin parsing issues, updater verification concerns, or local privilege issues), please report it responsibly:

1. **Do not** disclose the vulnerability publicly in open issues or pull requests until it has been reviewed.
2. Open a private security advisory on GitHub via the **Security -> Advisories -> Report a vulnerability** tab at `https://github.com/zishaneqbal/Aura_Studio/security/advisories`, or contact the maintainer directly.
3. Include:
   - A clear description of the issue and potential impact
   - Steps to reproduce or a minimal proof of concept
   - Aura Studio version and Windows version

## Security Practices in Aura Studio

- **Driverless HID & WMI**: Aura Studio communicates directly with local keyboard hardware using Windows HID, LampArray, and WMI/ATKACPI interfaces without running background network servers.
- **Exact Plugin Matching**: External hardware plugins are only installed when an exact `VID:PID` compatible plugin match is found.
- **Official Updates**: In-app updates are fetched exclusively over HTTPS from `https://api.github.com/repos/zishaneqbal/Aura_Studio/releases/latest` (with automatic IPv4 fallback using standard TLS verification), downloaded atomically to `%TEMP%\AuraStudio_Update\`, and automatically cleaned up after installation without modifying `%APPDATA%\AuraStudio\` settings or plugins.
