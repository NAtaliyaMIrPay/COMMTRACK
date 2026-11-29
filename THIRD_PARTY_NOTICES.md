# Third-Party Notices

COMMTRACK uses the separate packages listed below. They are not part of the
COMMTRACK Program, remain under their own licenses, and are not covered by
FURLS 1.0. FURLS applies only to the original COMMTRACK source code.

The packages are normally installed separately by `pip`, and their full license
texts are included in the corresponding distributions. If you redistribute a
bundled executable or otherwise include third-party code, include the full
license texts and copyright notices from those distributions.

No GPL, AGPL, or LGPL dependency is used.

## Runtime Dependencies

| Package | Tested version | License | Upstream |
| --- | --- | --- | --- |
| Typer | 0.29.3 | MIT | https://pypi.org/project/typer/ |
| Rich | 15.0.0 | MIT | https://pypi.org/project/rich/ |
| Textual | 8.2.8 | MIT | https://pypi.org/project/textual/ |
| annotated-doc | 0.0.7 | MIT | https://pypi.org/project/annotated-doc/ |
| annotated-types | 0.8.0 | MIT | https://pypi.org/project/annotated-types/ |
| linkify-it-py | 2.2.0 | MIT | https://pypi.org/project/linkify-it-py/ |
| markdown-it-py | 4.3.0 | MIT | https://pypi.org/project/markdown-it-py/ |
| mdit-py-plugins | 0.7.0 | MIT | https://pypi.org/project/mdit-py-plugins/ |
| mdurl | 0.1.2 | MIT | https://pypi.org/project/mdurl/ |
| platformdirs | 4.14.9 | MIT | https://pypi.org/project/platformdirs/ |
| pydantic | 2.14.4 | MIT | https://pypi.org/project/pydantic/ |
| pydantic-core | 2.50.5 | MIT | https://pypi.org/project/pydantic-core/ |
| Pygments | 2.21.0 | BSD-2-Clause | https://pypi.org/project/Pygments/ |
| shellingham | 1.5.4 | ISC | https://pypi.org/project/shellingham/ |
| typing-extensions | 4.16.0 | PSF-2.0 | https://pypi.org/project/typing-extensions/ |
| typing-inspection | 0.4.5 | MIT | https://pypi.org/project/typing-inspection/ |

On Windows, Typer and pytest may additionally install `colorama`
(BSD-3-Clause) as a platform-specific dependency.

## Development Dependencies

| Package | Tested version | License | Upstream |
| --- | --- | --- | --- |
| pytest | 9.2.0 | MIT | https://pypi.org/project/pytest/ |
| ruff | 0.17.6 | MIT | https://pypi.org/project/ruff/ |
| iniconfig | 2.3.1 | MIT | https://pypi.org/project/iniconfig/ |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | https://pypi.org/project/packaging/ |
| pluggy | 1.7.0 | MIT | https://pypi.org/project/pluggy/ |

Development dependencies are not required at runtime.

## Notes

- Versions are the ones used for the current test run. The ranges in
  `pyproject.toml` may resolve to newer compatible releases.
- This notice is informational and does not replace the license text shipped
  with each package.
