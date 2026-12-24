# Blog
Personal blog, written with Hugo.  
[https://juniperspring.org](https://juniperspring.org)

## Developer Quickstart
The content checks need [markdown-it-py](https://github.com/executablebooks/markdown-it-py) (`apt install python3-markdown-it` on Debian).

```bash
pre-commit install
pre-commit run --all-files
```

Build:
```bash
./scripts/build
```

## Spell Checking
Spell checking is done using [cspell](https://cspell.org/).  
The following assumes you have npm installed.
Install cspell globally:  
`npm install -g cspell@latest`  
Verify that cspell is installed and is in your $PATH:  
`cspell --version`  

cspell configuration is handled via `cspell.config.yaml`. For more information, see the [cspell configuration docs](https://cspell.org/configuration/).

