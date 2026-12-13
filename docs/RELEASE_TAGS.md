# OpenBEXI SPELL version history

Current prerelease · [v0.8.0-rc.3](https://github.com/arcazj/openbexi_spell_plugin/releases/tag/v0.8.0-rc.3) · [Release notes](RELEASE_NOTES.md) · [Installation](INSTALL.md)

Use [main](https://github.com/arcazj/openbexi_spell_plugin/tree/main) for the current source and [GitHub Pages](https://arcazj.github.io/openbexi_ide/) for the browser demo. The demo [ZIP](https://arcazj.github.io/openbexi_ide/OpenBEXI-SPELL-demo.zip) and [checksum](https://arcazj.github.io/openbexi_ide/SHA256SUMS.txt) are published together on Pages.

The table records the GitHub tags retired on December 13, 2026. Each link opens the exact source revision. File counts refer to uploaded release assets at that time and exclude generated source archives. SPELL v0.8 production qualification remains on hold.

| Former tag | Source commit | Release files |
| --- | --- | ---: |
| `v0.8.0-rc.2` | [`99618fb26`](https://github.com/arcazj/openbexi_spell_plugin/commit/99618fb269dbf84fada2614547865154c1e18429) | [4 files](https://api.github.com/repos/arcazj/openbexi_spell_plugin/releases/480714153) |
| `v0.8-rc1` | [`ce45fa4fd`](https://github.com/arcazj/openbexi_spell_plugin/commit/ce45fa4fd31b77cb97a1ef3621aa3906d2c94dda) | [19 files](https://api.github.com/repos/arcazj/openbexi_spell_plugin/releases/428226383) |
| `v0.7` | [`109a47af4`](https://github.com/arcazj/openbexi_spell_plugin/commit/109a47af47951e2fa54b60cb408a543b117f7f15) | [15 files](https://api.github.com/repos/arcazj/openbexi_spell_plugin/releases/419427847) |
| `v0.6` | [`1c8679c64`](https://github.com/arcazj/openbexi_spell_plugin/commit/1c8679c64e1ee25d2441b0c10f35678c36367e6c) | [21 files](https://api.github.com/repos/arcazj/openbexi_spell_plugin/releases/419089737) |
| `v0.5` | [`ca1fefe3f`](https://github.com/arcazj/openbexi_spell_plugin/commit/ca1fefe3fec941305e6f2f88ea3c3a53db3a8975) | [17 files](https://api.github.com/repos/arcazj/openbexi_spell_plugin/releases/415732366) |
| `v0.4.0` | [`e0d367bcc`](https://github.com/arcazj/openbexi_spell_plugin/commit/e0d367bccc76274ec1ac4d629d3afd3134e5d6d9) | [8 files](https://api.github.com/repos/arcazj/openbexi_spell_plugin/releases/413590524) |

## Download an archived file

GitHub no longer lists these releases after the tags were removed. The former download links return 404. The file counts above link directly to the retained GitHub release records. Each record lists the file names, asset API URLs and SHA-256 digests.

This PowerShell example downloads and verifies the archived checksum list. To retrieve another file, replace the release URL with the link from its row and set `$name` to the exact asset name. Use the `url` field for the asset. The `browser_download_url` field depends on the retired tag.

```powershell
$release = Invoke-RestMethod -Uri 'https://api.github.com/repos/arcazj/openbexi_spell_plugin/releases/480714153'
$name = 'SHA256SUMS.txt'
$asset = $release.assets | Where-Object { $_.name -ceq $name }
if (-not $asset) { throw "File absent from this release" }
if (Test-Path -LiteralPath $name) { throw "Choose a folder without this file" }
curl.exe --fail --location --silent --show-error --header "Accept: application/octet-stream" --output $name $asset.url
if ($LASTEXITCODE) { throw "GitHub download failed" }
$hash = (Get-FileHash -LiteralPath $name -Algorithm SHA256).Hash
if ("sha256:$hash" -ne $asset.digest) { throw "Checksum mismatch" }
```
