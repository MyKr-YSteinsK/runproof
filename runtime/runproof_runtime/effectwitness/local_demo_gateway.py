"""Start the packaged loopback transport around an existing local product."""
import argparse
import os
from urllib.parse import urlsplit

from .competition_agent_session import AgentProduct
from .product_local_contracts import SESSION
from .product_local_gateway import ORIGIN, server_for
from .product_local_session import ROOT, safe_path


BROWSER_PORT = urlsplit(ORIGIN).port


class DeferredProduct:
    """Bind the listener before opening a ledger or reserving a new owner."""

    product = None

    def __getattr__(self, name):
        return getattr(self.product, name)


def available_server(product, token):
    server = server_for(product, token, port=0)
    if server.server_port == BROWSER_PORT:
        # Keep the browser port bound while the OS assigns a different port.
        with server:
            return server_for(product, token, port=0)
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--nonce", required=True)
    parser.add_argument("--readonly", action="store_true")
    args = parser.parse_args()
    if not SESSION.fullmatch(args.nonce):
        parser.error("Expected a fresh hexadecimal nonce.")
    deferred = DeferredProduct()
    with available_server(deferred, os.environ.get("RPF100_GATEWAY_TOKEN")) as server:
        owner = safe_path(ROOT / ("competition-rpf114-" + args.nonce))
        if not args.readonly:
            AgentProduct.initialize(owner)
        with AgentProduct(owner).open(readonly=args.readonly) as opened:
            deferred.product = opened
            server.serve_forever()


if __name__ == "__main__":
    main()
