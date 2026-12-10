<a id="readme-top"></a>

[![Contributors][contributors-shield]][contributors-url]
[![Forks][forks-shield]][forks-url]
[![Stargazers][stars-shield]][stars-url]
[![Issues][issues-shield]][issues-url]
[![License][license-shield]][license-url]
[![LinkedIn][linkedin-shield]][linkedin-url]

<!-- PROJECT LOGO -->
<br />
<div align="center">
  <a href="https://github.com/TrevorLaneRay/NachaLibre">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="ScriptIcons/SourceImages/ScriptIconWhite.png" width="128" height="128">
      <source media="(prefers-color-scheme: light)" srcset="ScriptIcons/SourceImages/ScriptIconBlack.png" width="128" height="128">
      <img alt="NachaLibre Logo" src="ScriptIcons/SourceImages/ScriptIconBlack.png" width="128" height="128">
    </picture>
  </a>

<h3 align="center">NachaLibre</h3>

  <p align="center">
    An amateur's in-house solution to payroll processing.
    <br />
    <a href="https://github.com/TrevorLaneRay/NachaLibre/tree/main/Documentation"><strong>Explore the docs »</strong></a>
    <br />
    <a href="https://github.com/TrevorLaneRay/NachaLibre/issues/new?labels=bug&template=bug-report---.md">Report Bug</a>
    &middot;
    <a href="https://github.com/TrevorLaneRay/NachaLibre/issues/new?labels=enhancement&template=feature-request---.md">Request Feature</a>
  </p>
</div>


<!-- TABLE OF CONTENTS -->
<details>
  <summary>Table of Contents</summary>
  <ol>
    <li>
      <a href="#about-the-project">About The Project</a>
      <ul>
        <li><a href="#built-with">Built With</a></li>
      </ul>
    </li>
    <li>
      <a href="#getting-started">Getting Started</a>
      <ul>
        <li><a href="#prerequisites">Prerequisites</a></li>
        <li><a href="#installation">Installation</a></li>
      </ul>
    </li>
    <li><a href="#usage">Usage</a></li>
    <li><a href="#roadmap">Roadmap</a></li>
    <li><a href="#contributing">Contributing</a></li>
    <li><a href="#license">License</a></li>
    <li><a href="#contact">Contact</a></li>
    <li><a href="#acknowledgments">Acknowledgments</a></li>
  </ol>
</details>


<!-- ABOUT THE PROJECT -->
## About The Project
Have a big spreadsheet of people, their bank accounts, and amounts to pay?  
Need some way to push payments to many employees in bulk?  
...This is how.

[![NachaLibre Screen Shot][product-screenshot]](NachaOutput/20260212000934NachaFile.ach)


### Tools used during development
* [![VSCode][VSCode]][VSCode-url]
* [Python](https://www.python.org/)
* [Microsoft Excel](https://excel.cloud.microsoft/)
* [Notepad++](https://notepad-plus-plus.org/)
* No AI 😉


<!-- GETTING STARTED -->
## Getting Started
I'm assuming you've got your payroll laid out in a spreadsheet, in Microsoft Excel, Apple Numbers, LibreOffice Calc, or Google Docs.  
This is great for running preliminary calculations. Just export it as CSV when ready.  
(See the example spreadsheet and CSV in the [SourceCSVs folder](SourceCSVs) for reference.)

As for the script, you'll want some code editor to tweak it to your taste.  
Personally, I've been using Visual Studio Code lately.
Notepad++ is a rock-solid editor too, but not as much integration.

To actually run the script, there's two ways to go about it.  
You can run the script directly from source using the command `python -m nachalibre` in the root directory.  
Or you can launch it by double-clicking one of the launchers. (`NachaLibre.bat` on Windows, or `NachaLibre.sh` on MacOS/Linux)  

## Prerequisites / Recommendations
### Pick an editor for changing the script:
* VS Code (What I've personally been using as of late.)
  ```sh
  https://code.visualstudio.com/download
  ```
* Notepad++ (A bit less integrated, but a solid editor.)
  ```sh
  https://notepad-plus-plus.org/
  ```

### Installation
1. Take a deep breath. Get relaxed.
2. Download and install [Python](https://www.python.org/).
3. Set your editor to be the default for .py source files for easy editing of the script.
4. Download the git repo to somewhere easy to use. (Your desktop maybe?)


<!-- USAGE CLARIFICATION -->
## Usage
1. Have a read through the [Documentation](Documentation) folder. (Some useful info in the [manual](Documentation/Manual.md).)
2. Play around with the example files (See [SourceCSV.csv](SourceCSVs/SampleCSV.csv) and [SampleCSV.xlsx](SourceCSVs/SampleCSV.xlsx)).
3. Make sure to keep backups of previous versions of files. (Can't tell you how many times this saved me.)
4. Launch the script directly with `python -m nachalibre` or double-click one of the [Launchers](Launchers).
5. Use one of the [launchers](Launchers) to fire up the script.

_If you don't care to RTFM, I'll try my best to have the script hold your hand through it._


<!-- ROADMAP -->
## Roadmap
- [⏳] Add shortcut creation option at first launch, to make a fancy icon on the desktop (maybe multiple icons for easy access).
- [⏳] Rework the .ini settings file to prompt the user to enter settings, on first launch.
- [⏳] Implement addenda records to better clarify details on payees' end (i.e.: details seen in bank statements).
- [⏳] Warn about payment processing falling on bank holidays. (There shouldn't be too many, I'd think?)
- [⏳] Add ability to automatically split the batch if the amount approaches the daily bank limit.
  - [⏳] Add prompt to ask how much headroom is needed per day (to allow for manual payments outside of ACH) so we don't hit daily bank limit.
  - [⏳] Add ability to prioritize certain payees if payroll needs to be spread across multiple days because of daily bank limits.
- [⏳] Add "new payee" confirmation functionality, to notify about payees that haven't been paid in the past.
- [⏳] Add an option to save an audit trail that can be easily imported/viewed/edited in a spreadsheet for end-of-year 1099 tax purposes.
  - [⏳] Maybe a post-mortem option that asks each time if the previous .ach upload went okay with the bank?
## Stretch Goals
- [⏳] GUI. (Not everyone likes commandline.)
- [⏳] Precompiled binary releases. (Not all office workers know how to deploy Python.)

See the [open issues](https://github.com/TrevorLaneRay/NachaLibre/issues) for a full list of proposed features (and known issues).


<!-- CONTRIBUTING -->
## Contributing
Contributions of ideas would be **greatly appreciated**.  
I'm just doing this as a side project, so if you want to reproduce this as your own, I've licensed it so you can do so without worries. 😘  
If you've got a suggestion that would make this better, please fork the repo and create a pull request.  
You can also simply open an issue with the tag "enhancement".

1. Fork the Project
2. Create your Feature Branch (`git checkout -b feature/CheeseDip`)
3. Commit your Changes (`git commit -m 'Add some cheese.'`)
4. Push to the Branch (`git push origin feature/CheeseDip`)
5. Open a Pull Request

### Top contributors:

<a href="https://github.com/TrevorLaneRay/NachaLibre/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=TrevorLaneRay/NachaLibre" alt="contrib.rocks image" />
</a>


<!-- LICENSE -->
## License
<a href="https://github.com/TrevorLaneRay/NachaLibre">NachaLibre</a> by <a href="https://github.com/TrevorLaneRay">Trevor Ray</a> is marked <a href="https://creativecommons.org/publicdomain/zero/1.0/">CC0 1.0</a>

<img src="https://mirrors.creativecommons.org/presskit/icons/cc.svg" alt="" style="max-width: 1em;max-height:1em;margin-left: .2em;"><img src="https://mirrors.creativecommons.org/presskit/icons/zero.svg" alt="" style="max-width: 1em;max-height:1em;margin-left: .2em;">


<!-- CONTACT -->
## Contact
Trevor Ray - [@TrevorLaneRay](https://x.com/TrevorLaneRay) - trevorlaneray@gmail.com

Project Link: [https://github.com/TrevorLaneRay/NachaLibre](https://github.com/TrevorLaneRay/NachaLibre)


<!-- ACKNOWLEDGMENTS -->
## Acknowledgments
* [NACHA](https://www.nacha.org/) - The people behind the ACH network.
* [Treasury Software](https://www.treasurysoftware.com/) - The inspiration for this project.
* [Intuit Quickbooks](https://quickbooks.intuit.com/ca/pricing/) - The motivation to avoid proprietary software and predatory vendor lock-in.
* [GroggyOtter](https://github.com/GroggyOtter/ahkv2_definition_rewrite) - Made my life so much better with AHK integration for VSCode during early prototyping.
* [othneildrew](https://github.com/othneildrew/Best-README-Template) - Definitely made creating this ReadMe easier.

<p align="right">(<a href="#readme-top">back to top</a>)</p>


<!-- MARKDOWN LINKS & IMAGES -->
[contributors-shield]: https://img.shields.io/github/contributors/TrevorLaneRay/NachaLibre.svg?style=for-the-badge
[contributors-url]: https://github.com/TrevorLaneRay/NachaLibre/graphs/contributors
[forks-shield]: https://img.shields.io/github/forks/TrevorLaneRay/NachaLibre.svg?style=for-the-badge
[forks-url]: https://github.com/TrevorLaneRay/NachaLibre/network/members
[stars-shield]: https://img.shields.io/github/stars/TrevorLaneRay/NachaLibre.svg?style=for-the-badge
[stars-url]: https://github.com/TrevorLaneRay/NachaLibre/stargazers
[issues-shield]: https://img.shields.io/github/issues/TrevorLaneRay/NachaLibre.svg?style=for-the-badge
[issues-url]: https://github.com/TrevorLaneRay/NachaLibre/issues
[license-shield]: https://img.shields.io/github/license/TrevorLaneRay/NachaLibre.svg?style=for-the-badge
[license-url]: https://github.com/TrevorLaneRay/NachaLibre/blob/main/LICENSE.txt
[linkedin-shield]: https://img.shields.io/badge/-LinkedIn-black.svg?style=for-the-badge&logo=linkedin&colorB=555
[linkedin-url]: https://linkedin.com/in/trevorlaneray
[product-screenshot]: Documentation/ExampleOutputScreenshot.png
<!-- Shields.io badges. -->
[VSCode]: https://custom-icon-badges.demolab.com/badge/Visual%20Studio%20Code-0078d7.svg?logo=vsc&logoColor=white
[VSCode-url]: https://code.visualstudio.com/