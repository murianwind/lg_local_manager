# Adapted from rusthinq-local (https://github.com/3735943886/rusthinq-local), GPL-2.0-or-later.
# Changes: package and domain renamed, the config entry type replaced by this integration's.

"""IL entities of this platform, created by the ildevice hub."""

from .rusthinq.platform import platform_setup

async_setup_entry = platform_setup(__name__)
