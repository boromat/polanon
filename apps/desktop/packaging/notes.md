PolAnon Desktop {version}: a program for your own computer that replaces personal data in text and files with labels before an AI sees them, and puts the real data back into its answer. It is pseudonymisation, not anonymisation: whoever has the table of labels can bring the data back.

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

The program connects to no other computer: no updates, no statistics. New versions appear only on this page.

---

### Po polsku

PolAnon na komputer zamienia dane osobowe w tekście i plikach na etykiety, zanim zobaczy je AI, a potem wstawia prawdziwe dane do odpowiedzi. To pseudonimizacja, nie anonimizacja.

**To wersja próbna.** Program dla Windows był instalowany, używany i odinstalowany na prawdziwym komputerze. Ten dla macOS i Linuksa uruchomił tylko automatyczny test. Przejrzyj każdy zamaskowany tekst, zanim go wyślesz.

Pliki nie są podpisane, dlatego system pokaże ostrzeżenie:

- **Windows**: „System Windows ochronił ten komputer”. Wybierz **Więcej informacji**, potem **Uruchom mimo to**. Gdy działa inteligentna kontrola aplikacji (Smart App Control) albo decyduje administrator firmy, tego przycisku może nie być i programu nie da się tam uruchomić.
- **macOS** za pierwszym razem nie otworzy programu. Wejdź wtedy w **Ustawienia systemowe > Prywatność i ochrona**, przewiń w dół i wybierz **Otwórz mimo to**.
- **Linux**: pozwól plikowi się uruchamiać, `chmod +x PolAnon-Desktop-*.AppImage`. Strona otworzy się w przeglądarce, a program kończy się w terminalu obok.

Pierwsze uruchomienie może potrwać pół minuty, bo antywirus czyta nowe pliki. Następne trwają kilka sekund. Ostrzeżenie pomijaj tylko dla pliku z tej strony.

Program nie łączy się z żadnym innym komputerem: nie szuka aktualizacji i nie zbiera statystyk.
