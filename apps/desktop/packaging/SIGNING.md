# Signing and the stores: what is possible today

The installers are not signed. This is what it would take to change that, read in the documentation on
31 December 2026. Nothing here has been applied for. Check the linked pages again before acting:
the terms change.

## Windows

| Way | Cost | Can be used for this app? | What people see |
|---|---|---|---|
| No signature, as now | free | yes | SmartScreen: "More info", "Run anyway". Every version starts again from no reputation. Smart App Control and company rules may block it altogether |
| SignPath Foundation | free | not as things stand, see below | the publisher is SignPath Foundation; warnings until the certificate or the file has a reputation |
| Microsoft Store, as MSIX | free | yes, after making an MSIX package | no warning: Microsoft signs the package again |
| Microsoft Store, as our `setup.exe` | the price of a certificate | only signed, with every program file in it | no SmartScreen warning |
| Azure Artifact Signing | about 9.99 USD a month | not for a private person in Poland: persons only in the USA and Canada, organisations also in the EU | warnings until it has a reputation |
| A certificate from a CA (OV) | about 150 to 300 USD a year | yes | warnings until it has a reputation |

An EV certificate no longer avoids the warning, so its higher price buys nothing here.
Sources: [code signing options](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options),
[SmartScreen reputation](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation).

### SignPath Foundation

Its [terms](https://signpath.org/terms.html), marked as a draft on the page, ask among other things for:

- an OSI-approved licence for every component **"without commercial dual-licensing"**, and no proprietary
  code. `CONTRIBUTING.md` keeps the right to release `apps/` under other terms too. That reservation has
  to be cleared with them, or given up, **before** applying;
- a project that is maintained and **already released** in the form that is to be signed, so an unsigned
  release comes first;
- a build from the public source that they can verify, and a person who approves every release by hand;
- a "Code signing policy" section on the project's page, which names them, the people with each role and
  the privacy policy;
- multi-factor authentication for everybody with access to the repository;
- an uninstaller, and the product's name and version in the files. Both are there already.

Application: [signpath.org/apply](https://signpath.org/apply). The form could not be read without
filling it in, so what it asks is not known here.

### Microsoft Store

- [A developer account](https://learn.microsoft.com/en-us/windows/apps/publish/partner-center/open-a-developer-account)
  is free, for a person and for a company. A person shows an identity document and a selfie. The account of
  a person is for apps that are not part of a business, trade or profession; otherwise it is a company
  account, and one cannot be changed into the other later.
- **MSIX** needs [no certificate](https://learn.microsoft.com/en-us/windows/apps/publish/faq/get-started-with-the-microsoft-store):
  the Store signs it. It would be a second package next to this installer, not built yet.
- **Our `setup.exe`** would need [a signature](https://learn.microsoft.com/en-us/windows/apps/publish/publish-your-app/msi/app-package-requirements)
  that leads to a CA in Microsoft's root programme, on the installer and on every program file inside.
- An app that reads personal data needs a privacy policy at an address of its own
  ([policy 10.5.1](https://learn.microsoft.com/en-us/windows/apps/publish/store-policies)), even when it
  sends nothing anywhere.

### winget

- A pull request with manifests to [microsoft/winget-pkgs](https://github.com/microsoft/winget-pkgs), and
  Microsoft's contributor agreement. No account and no fee.
- The [policies](https://learn.microsoft.com/en-us/windows/package-manager/package/windows-package-manager-policies)
  and the [validation](https://github.com/microsoft/winget-pkgs/blob/master/doc/Validation.md) name no
  signature as a condition for an `.exe`. The installer is scanned by several antivirus engines, its address
  is checked against SmartScreen, and an unsigned file has a harder time with both.
- It has to install silently for an ordinary user and come from the publisher's own address, one per
  version. This installer does (`InstallerType: inno`, `Scope: user`), and `smoke.py` tries exactly that.

## macOS

Without the warning it takes a Developer ID certificate and Apple's notarisation, and for those a
membership in the [Apple Developer Program](https://developer.apple.com/programs/whats-included/), 99 USD
a year. Its waiver of the fee is for nonprofits, schools and public bodies. The same membership would
cover the App Store. Until then macOS opens the app only after
[Open Anyway](https://support.apple.com/en-us/102445) in the settings.

## Linux

An AppImage needs no signature. The release has the SHA-256 of every file.

## A sensible order

1. The first release unsigned, as a pre-release.
2. winget, once that release has stood for a while without a false alarm of an antivirus.
3. The Microsoft Store with an MSIX package: the only free way to no warning at all.
4. SignPath Foundation, if the reservation in `CONTRIBUTING.md` can go.
