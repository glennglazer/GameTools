# GameTools

A crafting assistant for computer RPGs. Ask natural-language questions about alchemy, enchanting, smithing, crafting materials, and builds — GameTools queries a local SQLite database and answers using Claude.

**Current coverage**
- **The Elder Scrolls**: Morrowind, Oblivion, Skyrim (including Creation Club)
- **Dragon Age**: Origins, Awakening, Dragon Age II, Inquisition, The Veilguard

---

## Installation

### Windows (10 / 11, x64)

1. Download `GameTools_<version>_Setup.exe` from the [latest release](../../releases/latest).
2. Run the installer. Windows SmartScreen may show a warning because the binary is unsigned — click **More info → Run anyway**.
3. GameTools is installed to `%LocalAppData%\GameTools` and a shortcut is added to the Start menu.
4. Launch **GameTools** from the Start menu. Your browser opens automatically.

To uninstall: **Settings → Apps → GameTools → Uninstall**.

### macOS (Apple Silicon; Intel via Rosetta 2)

1. Download `GameTools_<version>_macOS.dmg` from the [latest release](../../releases/latest).
2. Open the DMG and drag **GameTools.app** to your Applications folder.
3. The first time you open it, macOS Gatekeeper will block it because it is not notarized. To allow it:
   - **Right-click** (or Control-click) **GameTools.app → Open**
   - Click **Open** in the dialog that appears
   - On macOS 15+: go to **System Settings → Privacy & Security**, scroll to the bottom, and click **Open Anyway**
4. Your browser opens automatically.

### Running from source

Requires Python 3.11+ and an internet connection to install dependencies.

```bash
git clone https://github.com/glennglazer/GameTools.git
cd GameTools
pip install -r executables/src/requirements.txt
python executables/src/main.py
```

---

## First-time setup

1. When GameTools opens in your browser, click the **⚙ Settings** icon (top right).
2. Enter your [Anthropic API key](https://console.anthropic.com). The key is stored in your OS credential store (Windows Credential Manager / macOS Keychain) and never leaves your machine.
3. Use the **sidebar tabs** to switch between The Elder Scrolls and Dragon Age.
4. Start asking questions.

Your API key is never bundled into the application and is not included in this release.

---

## Example questions

- *"Which Skyrim alchemy ingredients share the Fortify Sneak effect?"*
- *"What materials do I need to build the full West Wing Greenhouse at Lakeview Manor?"*
- *"I want to craft the Refined Prowler Coat with 288 armor, +5 Dexterity, and +5 Cunning — which materials achieve that?"*
- *"What soul gem do I need to enchant a weapon with Paralyze in Oblivion?"*

---

## License

MIT — see [LICENSE.txt](LICENSE.txt).

Game data sourced from the [Unofficial Elder Scrolls Pages](https://en.uesp.net) and the [Fandom Elder Scrolls Wiki](https://elderscrolls.fandom.com). All Elder Scrolls content is property of Bethesda Softworks / ZeniMax Media.

Game data also sourced from the [Dragon Age Wiki](https://dragonage.fandom.com). All Dragon Age content is property of BioWare / Electronic Arts.
