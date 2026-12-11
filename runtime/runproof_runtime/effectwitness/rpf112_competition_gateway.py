"""One-session competition entry point for the existing local product."""
import argparse
import os
import re

from .product_local_contracts import canonical, source_identity
from .product_local_gateway import DEFAULT_GATEWAY_PORT, server_for
from .product_local_session import ROOT, Product, safe_path


class CompetitionProduct(Product):
    family = "competition-product"

    def capability(self):
        result = super().capability()
        result["remaining"] = int(result["latest"] is None and result["remaining"] > 0)
        return result


def competition_owner(nonce):
    if not re.fullmatch(r"[a-f0-9]{32}", nonce, re.ASCII):
        raise ValueError("COMPETITION_NONCE_REQUIRED")
    return safe_path(ROOT / f"competition-rpf112-{nonce}")


def claim_owner(nonce):
    owner = competition_owner(nonce)
    CompetitionProduct.initialize(owner)
    with (owner / "rpf112-owner.json").open("xb") as handle:
        handle.write(canonical({"nonce": nonce, "source": source_identity(), "max_sessions": 1}))
        handle.flush()
        os.fsync(handle.fileno())
    return owner


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nonce", required=True)
    parser.add_argument("--auto-port", action="store_true", help="bind an available local gateway port")
    args = parser.parse_args()
    token = os.environ.get("RPF100_GATEWAY_TOKEN", "")
    if not re.fullmatch(r"[a-f0-9]{64}", token, re.ASCII):
        raise SystemExit("GATEWAY_TOKEN_REQUIRED")
    owner = claim_owner(args.nonce)
    product = CompetitionProduct(owner)
    port = 0 if args.auto_port else DEFAULT_GATEWAY_PORT
    with server_for(product, token, port) as server, product.open():
        server.serve_forever()


if __name__ == "__main__":
    main()
