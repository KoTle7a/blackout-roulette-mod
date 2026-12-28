# Contributing to Blackout Roulette

Thank you for your interest in contributing!

## Rules Before Opening a Pull Request

1. **Never commit copyrighted game assets**: Do not commit `.pck`, `.pak`, `.ucas`, `.utoc`, `.png` spritesheets, `.wav`/`.ogg`/`.mp3` audio extracted from either game, or personal `config.json` files.
2. **Keep paths portable**: Use `src/path_resolver.py` and relative paths; never hardcode `C:\Users\...` paths.
3. **Run unit tests**:
   ```bash
   python -m unittest discover -s tests -v
   ```
4. **Preserve Windows `.bat` CRLF endings**: `.gitattributes` handles this automatically.

## Packaging

Run `py tools/build_release.py --windows` on 64-bit Windows with the development dependencies installed. This writes the Python ZIP and the standalone Windows ZIP to `dist/`. For a Python-only archive, run `python3 tools/build_release.py`. The builder copies an explicit file list into clean staging folders and validates the archives. Do not zip a working installation.

## Reporting Bugs

Please open an issue using the Bug Report template and attach the output of:
```bat
py tools\env_check.py
```
(Remove any personal usernames from paths if desired.)
