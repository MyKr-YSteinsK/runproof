"""Expose the offline Agent through the existing token-bound loopback transport."""
import argparse
import os

from .competition_agent_session import AgentProduct
from .product_local_gateway import DEFAULT_GATEWAY_PORT, server_for
from .product_local_session import ROOT, safe_path
from .product_local_contracts import SESSION


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nonce", required=True)
    parser.add_argument("--readonly", action="store_true")
    parser.add_argument("--auto-port", action="store_true", help="bind an available local gateway port")
    args = parser.parse_args()
    if not SESSION.fullmatch(args.nonce):
        parser.error("Expected a fresh hexadecimal nonce.")
    owner = safe_path(ROOT / ("competition-rpf114-" + args.nonce))
    product_token = os.environ.get("RPF100_GATEWAY_TOKEN")
    # Reserve the verified socket before allocating an owner.
    class BoundAgent:
        product = None

        def capability(self):
            return self.product.capability()

        def lookup(self, *args):
            return self.product.lookup(*args)

        def investigate(self, record):
            return self.product.investigate(record)

        def create(self, body):
            return self.product.create(body)

    bound = BoundAgent()
    port = 0 if args.auto_port else DEFAULT_GATEWAY_PORT
    with server_for(bound, product_token, port) as server:
        if not args.readonly:
            AgentProduct.initialize(owner)
        with AgentProduct(owner).open(readonly=args.readonly) as product:
            bound.product = product
            server.serve_forever()


if __name__ == "__main__":
    main()
