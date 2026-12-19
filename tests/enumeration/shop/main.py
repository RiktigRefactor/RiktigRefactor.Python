import shop
from shop import Cart, Product, Pricing, apply_tax, pad
from shop.models import Limits
from shop.util import join_names
from shop.util.events import Bus, collector, make_logger
import shop.pricing as pricing_mod


def build_cart(specs):
    cart = Cart()
    for spec, qty in specs:
        name, price = Product.parse(spec)
        cart.add(Product(name, price, "food" if price < 3 else None), qty)
    return cart


def run():
    log, dump = make_logger("#")
    Bus.on("added", log)
    Bus.on("closed", lambda items, dropped: log("closed", len(items), dropped))
    cart = build_cart([("Good Book: 12.5", 2), ("Apple Pie:2.25", 150), ("Tea: 1", 0)])
    print(cart.names(), [q for _, q in cart.lines])
    print([p.key() for p, _ in cart.lines], [p.kind for p, _ in cart.lines])
    gross = cart.total(Pricing.bulk)
    print(Pricing.round_money(gross), Limits.MAX_QTY, Limits.clamp(-5), Pricing.TAX)
    taxed = [apply_tax(p.price * q, p.kind) for p, q in cart.lines]
    taxed.append(apply_tax(10))
    taxed.append(apply_tax(10))
    print(taxed, shop.price_calls, pricing_mod.price_calls, pricing_mod.cache_size())
    gen = collector(2)
    sizes = [next(gen)]
    sizes.append(gen.send("a"))
    sizes.append(gen.throw(KeyError("x")))
    sizes.append(gen.send("b"))
    sizes.append(gen.send("c"))
    gen.close()
    print(sizes, Bus.history)
    for line in dump():
        print(pad(line, 24), "|")
    print(join_names(cart.names()), shop.slug("Hello, World!"), shop.__version__)
    print(pricing_mod.ceil_price(2.1))


if __name__ == "__main__":
    run()
