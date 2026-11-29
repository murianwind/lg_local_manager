# Third-party notices

This project is licensed under GPL-2.0-or-later (see `LICENSE`).

## ipTIME Manager (MIT)

The way this project talks to ipTIME routers (the beta web UI's JSON-RPC at
`/cgi/service.cgi`, session handling and the read-modify-write-verify discipline for
settings) follows the approach of [ipTIME Manager](https://github.com/plplaaa2/iptime_manager)
by its contributors. Its license text, as required, follows.

```
MIT License

Copyright (c) 2026 iptime_manager contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## rusthinq-local (GPL-2.0-or-later)

`custom_components/lg_local_manager/rusthinq/` and the thin platform modules next to it
(`climate.py`, `fan.py`, and so on) are adapted from
[rusthinq-local](https://github.com/3735943886/rusthinq-local), the Home Assistant integration
that runs the [rusthinq](https://github.com/3735943886/rusthinq) daemon. It is licensed under
GPL-2.0-or-later, like this project; each adapted file says so in its first lines. Changes: the
package and domain were renamed, the config entry type is this integration's, and the parts this
integration does not use (backup, migration, diagnostics download, LG sign-in for now) were left
out. At run time the integration installs the `rusthinq` package (the daemon binaries) and
`ildevice-homeassistant` from PyPI and downloads the driver scripts of
[rusthinq-scripts](https://github.com/3735943886/rusthinq-scripts).
