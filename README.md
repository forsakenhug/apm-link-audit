# APM Link Audit

Check the local links in the **installed** agent and skill Markdown, not just the package source. For example, a deployed document can keep a bare filename although the context file lives inside another package's `apm_modules/<owner>/<repo>/.apm/context`.

```sh
python apm_link_audit.py /path/to/consumer
python apm_link_audit.py /path/to/consumer --json
```

By default the audit reads `.opencode/agents`, `.github/agents`, and `.agents/skills` under the consumer workspace. To check another installed directory, add one or more `--scan DIR` flags (relative to the workspace). Each local target is resolved from the document containing the link.

A missing bare filename with exactly one candidate under the installed APM dependency contexts gets a suggested **relative** destination. Multiple candidates are listed without choosing one. A path outside the workspace is reported separately. The audit does not write files, fetch URLs, or run APM.

Example when a deployed skill keeps a broken bare context link:

```text
.agents/skills/team/SKILL.md:8: unique-context-match: bu.context.md
  candidate: apm_modules/org/bu/.apm/context/bu.context.md
  suggested target: ../../../apm_modules/org/bu/.apm/context/bu.context.md
```

Exit status: **0** clean, **1** broken links, **2** bad input or no installed documents. Python 3.10+, no dependencies.

Scope: single-line inline Markdown links with ordinary or angle-bracket destinations. Fenced/indented code, inline code and HTML comments are ignored. External URLs, standalone anchors, reference-style links, raw HTML links, multiline or nested-parenthesis syntax, and anchor validity are not checked. Not a general Markdown parser, package dependency resolver, or APM fix.

```sh
python -m unittest -v
```
