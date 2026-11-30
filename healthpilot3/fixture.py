"""Wait for the pinned OpenEMR database before portal initialization."""

import re
import time

from healthpilot2.openemr_discharge import DischargeFixture

STARTUP_SECONDS = 300


class PortalDischargeFixture(DischargeFixture):
    def _compose(self, *args, input_text=None, check=True):
        result = super()._compose(*args, input_text=input_text, check=check)
        if args != ("up", "-d") or result.returncode:
            return result

        # The pinned entry point starts its own readiness clock after Compose up.
        # Wait here for the database schema on slower hosts.
        print(f"Waiting up to {STARTUP_SECONDS} seconds for the OpenEMR database...", flush=True)
        deadline = time.monotonic() + STARTUP_SECONDS
        while True:
            probe = self._db("SELECT 1 FROM globals LIMIT 1;", check=False)
            if probe.returncode == 0:
                return result
            if time.monotonic() >= deadline:
                status = super()._compose("ps", "--all", check=False)
                if status.returncode == 0 and status.stdout.strip():
                    print(status.stdout.rstrip(), flush=True)
                error = re.search(r"\bERROR (\d+)", probe.stderr)
                reason = f"MariaDB error {error[1]}" if error else f"probe exit {probe.returncode}"
                raise RuntimeError(f"OpenEMR database initialization timed out ({reason})")
            time.sleep(1)
