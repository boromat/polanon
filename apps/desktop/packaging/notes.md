PolAnon Desktop {version}: a chat with your own AI on your own computer. It replaces personal data in your messages and files with labels before they leave, and puts the real data back into the answers. It works with an API key of OpenAI, Anthropic or OpenRouter, with a server compatible with OpenAI, or with a model on your computer in Ollama or LM Studio. A ChatGPT Plus or Claude Pro or Max subscription cannot be connected. It is pseudonymisation, not anonymisation: whoever has the table of labels can bring the data back.

**This is a trial version.** The Windows program has been installed, used and uninstalled on a real computer. The one for macOS and Linux has only been started by an automatic test. Look through every masked text before you send it.

| Your computer | File |
|---|---|
| Windows 10 or 11 | `PolAnon-Desktop-{version}-windows-x64-setup.exe` |
| Windows, without installing | `PolAnon-Desktop-{version}-windows-x64-portable.zip` |
| Mac with an Apple processor, macOS 14 or newer | `PolAnon-Desktop-{version}-macos-arm64.dmg` |
| Mac with an Intel processor, macOS 14 or newer | `PolAnon-Desktop-{version}-macos-x86_64.dmg` |
| Linux, 64-bit Intel or AMD | `PolAnon-Desktop-{version}-linux-x86_64.AppImage` |

### The files are not signed, so the system will warn you

- **Windows** says "Windows protected your PC": choose **More info**, then **Run anyway**. Where Smart App Control is on, or a company's administrator decides, Windows may offer no such button, and the program cannot be started there.
- **macOS** refuses to open the program the first time. Then open **System Settings > Privacy & Security**, scroll down and choose **Open Anyway**.
- **Linux**: allow the file to run, `chmod +x PolAnon-Desktop-*.AppImage`. The page opens in your browser, and the terminal beside it ends the program.

The first start may take half a minute, while the system's antivirus reads the new files; later ones take a few seconds.

Get past the warning only for a file from this page. `SHA256SUMS.txt` has the sum of each: compare it with `Get-FileHash FILE` on Windows, `shasum -a 256 FILE` on a Mac, `sha256sum FILE` on Linux.

The program connects only to the AI you set up, and sends it masked text: no updates, no statistics. Chats stay on your computer, encrypted, and API keys in the credential store of the system. New versions appear only on this page.

---

### Po polsku

PolAnon na komputer to czat z Twoim AI. Zamienia dane osobowe w wiadomościach i plikach na etykiety, zanim opuszczą komputer, a potem wstawia prawdziwe dane do odpowiedzi. Działa z kluczem API OpenAI, Anthropic lub OpenRouter, z serwerem zgodnym z OpenAI albo z modelem na Twoim komputerze w Ollama lub LM Studio. Abonamentu ChatGPT Plus ani Claude Pro lub Max nie da się podłączyć. To pseudonimizacja, nie anonimizacja.

**To wersja próbna.** Program dla Windows był instalowany, używany i odinstalowany na prawdziwym komputerze. Ten dla macOS i Linuksa uruchomił tylko automatyczny test. Przejrzyj każdy zamaskowany tekst, zanim go wyślesz.

Pliki nie są podpisane, dlatego system pokaże ostrzeżenie:

- **Windows**: „System Windows ochronił ten komputer”. Wybierz **Więcej informacji**, potem **Uruchom mimo to**. Gdy działa inteligentna kontrola aplikacji (Smart App Control) albo decyduje administrator firmy, tego przycisku może nie być i programu nie da się tam uruchomić.
- **macOS** za pierwszym razem nie otworzy programu. Wejdź wtedy w **Ustawienia systemowe > Prywatność i ochrona**, przewiń w dół i wybierz **Otwórz mimo to**.
- **Linux**: pozwól plikowi się uruchamiać, `chmod +x PolAnon-Desktop-*.AppImage`. Strona otworzy się w przeglądarce, a program kończy się w terminalu obok.

Pierwsze uruchomienie może potrwać pół minuty, bo antywirus czyta nowe pliki. Następne trwają kilka sekund. Ostrzeżenie pomijaj tylko dla pliku z tej strony.

Program łączy się tylko z AI, które podłączysz, i wysyła tam zamaskowany tekst: nie szuka aktualizacji i nie zbiera statystyk. Czaty zostają na Twoim komputerze, zaszyfrowane, a klucze API w magazynie haseł systemu.
