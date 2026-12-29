**SPADE, ready to install on Windows, Ubuntu/Debian and macOS.** No git, Python or terminal needed. Everything SPADE shows is simulated; the assistant is experimental.

| Your computer | File |
|---|---|
| Windows 10/11, 64-bit | `SPADE-Setup-….exe` |
| Ubuntu 22.04 or newer, Debian 12 or newer (x86_64) | `SPADE-…-linux-x86_64.deb` |
| Mac with an M1 or newer | `SPADE-…-macos-apple-silicon.pkg` |
| Mac with an Intel processor | `SPADE-…-macos-intel.pkg` |

1. Download the file for your computer and double-click it. On Ubuntu you can also run `sudo apt install ./<file>.deb` in the download folder.
2. The installers are not signed, so the system warns the first time. **Windows:** More info → Run anyway. **macOS:** close the warning, then System Settings → Privacy & Security → Open Anyway.
3. Open **SPADE** from the Start menu, the applications menu or the Applications folder of your user. A window starts it and the browser opens at http://localhost:8501. Close that window to stop SPADE. The first start takes longer.

It needs about 3 GB of disk. Your work is kept when you update or uninstall. For the assistant, install [Ollama](https://ollama.com) too ([guide](https://github.com/lucianoradrigan/SPADE/blob/main/docs/INSTALL.md)).

This build is version 0.5.2 **plus the changes made after it**: the Motor Twin page; in RL Lab, MPC and DRL on an AC motor, the voltage limit, random loads and the signals chart; and the assistant's warning, with suggested values, when the values of a page are not like those of a real machine (it never blocks a run).

**Checked** on GitHub's machines: each installer was installed on a clean system, the smoke test passed and the app answered. **Not checked:** the first opening on a person's Windows or Mac. There are no OpenModelica FMUs for Intel Macs.

---

**SPADE listo para instalar en Windows, Ubuntu/Debian y macOS.** Sin git, Python ni terminal. Todo lo que muestra SPADE es simulado; el asistente es experimental.

1. Descarga el archivo de tu equipo (tabla de arriba) y haz doble clic. En Ubuntu también sirve `sudo apt install ./<archivo>.deb` en la carpeta de descargas.
2. Los instaladores no están firmados y el sistema avisa la primera vez. **Windows:** Más información → Ejecutar de todas formas. **macOS:** cierra el aviso y ve a Ajustes del Sistema → Privacidad y seguridad → Abrir igualmente.
3. Abre **SPADE** desde el menú Inicio, el menú de aplicaciones o la carpeta Aplicaciones de tu usuario. Una ventana lo inicia y el navegador se abre en http://localhost:8501. Cierra esa ventana para detenerlo. La primera vez tarda más.

Ocupa unos 3 GB. Tu trabajo se conserva al actualizar o desinstalar. Para el asistente instala también [Ollama](https://ollama.com).
