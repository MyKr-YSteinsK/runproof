"""One-session competition entry point for the existing local product."""
import argparse
import os
import re

from .local_demo_gateway import DeferredProduct, available_server
from .product_local_contracts import canonical, source_identity
from .product_local_gateway import server_for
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
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--auto-port", action="store_true", help="Use an available loopback port for the packaged proxy.")
    parser.add_argument("--nonce", required=True)
    args = parser.parse_args()
    token = os.environ.get("RPF100_GATEWAY_TOKEN", "")
    if not re.fullmatch(r"[a-f0-9]{64}", token, re.ASCII):
        raise SystemExit("GATEWAY_TOKEN_REQUIRED")
    competition_owner(args.nonce)  # Validate before reserving a listener.
    deferred = DeferredProduct()
    listen = available_server if args.auto_port else server_for
    with listen(deferred, token) as server:
        owner = claim_owner(args.nonce)
        with CompetitionProduct(owner).open() as product:
            deferred.product = product
            server.serve_forever()


if __name__ == "__main__":
    main()
