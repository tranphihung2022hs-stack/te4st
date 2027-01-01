# Sell ('=', half value) + restock ('#') mod for DCSS 0.35.0.
# Run from the folder that contains crawl-ref/, on an unmodified source.
from pathlib import Path

path = Path("crawl-ref/source/shopping.cc")
src = path.read_text(encoding="utf-8")

def insert(anchor, code, after=False, start=0):
    global src
    i = src.find(anchor, start)
    if i < 0:
        raise SystemExit("Khong tim thay: " + anchor)
    if after:
        i += len(anchor)
    src = src[:i] + code + src[i:]

if "restock_shop" in src:
    raise SystemExit("shopping.cc da duoc mod roi")

insert('#include "dgn-overview.h"\n', '#include "dungeon.h"\n', after=True)

insert('    void purchase_selected();\n', '''    void sell_item();
    void restock_shop();
    string restock_key() const;
    int restock_cost() const;
    string mod_msg;
''', after=True)

insert('+ " put item on shopping list");\n', r'''
    if (can_purchase)
    {
        m += make_stringf("\n[<w>=</w>] sell an item  [<w>#</w>] restock (%d gold)",
                          restock_cost());
    }
    if (!mod_msg.empty())
        top_line = "<lightgreen>" + mod_msg + "</lightgreen>\n" + top_line;
''', after=True)

insert('void ShopMenu::resort()\n', r'''static int _sell_price(const item_def& item)
{
    return max(1, static_cast<int>(item_value(item, item.is_identified()) / 2));
}

// One counter per shop (level + position), stored in the save file.
string ShopMenu::restock_key() const
{
    return make_stringf("restock_%s_%d_%d", pos.id.describe().c_str(),
                        pos.pos.x, pos.pos.y);
}

// 1, 6, 11, 16, ...
int ShopMenu::restock_cost() const
{
    const string key = restock_key();
    const int count = you.props.exists(key) ? you.props[key].get_int() : 0;
    return 1 + 5 * count;
}

void ShopMenu::restock_shop()
{
    const int cost = restock_cost();
    if (you.gold < cost)
    {
        mod_msg = make_stringf("You need %d gold to restock.", cost);
        return;
    }

    more = formatted_string::parse_string(make_stringf(
        "<yellow>Restock this shop for %d gold? (y/N)</yellow>\n", cost));
    update_more();
    if (!yesno(nullptr, true, 'n', false, false, true))
        return;

    // Let the dungeon builder roll new stock, then keep the old shop
    // (name, prices) and swap in only the new items.
    const shop_struct old_shop = shop;
    shop.stock.clear();
    place_spec_shop(old_shop.pos, old_shop.type);
    const auto new_stock = shop.stock;
    shop = old_shop;
    shop.stock = new_stock;

    const string key = restock_key();
    const int count = (cost - 1) / 5;
    you.props[key] = count + 1;
    you.del_gold(cost);

    // The old menu entries point at the old items: rebuild them.
    clear();
    init_entries();
    resort();
    mod_msg = make_stringf("Restocked for %d gold.", cost);
}

void ShopMenu::sell_item()
{
    const int slot = prompt_invent_item("Sell which item?", menu_type::invlist,
                                        OSEL_ANY);
    if (slot < 0)
        return;

    item_def& item = you.inv[slot];
    if (item_is_equipped(item) || item_is_melded(item))
    {
        mod_msg = "Take that off or unwield it before selling it.";
        return;
    }
    if (item.base_type == OBJ_ORBS || item.base_type == OBJ_RUNES
        || item.base_type == OBJ_GEMS)
    {
        mod_msg = "I can't buy that.";
        return;
    }

    const int price = _sell_price(item);
    const string name = item.name(DESC_A);
    more = formatted_string::parse_string(make_stringf(
        "<yellow>Sell %s for %d gold? (y/N)</yellow>\n", name.c_str(), price));
    update_more();
    if (!yesno(nullptr, true, 'n', false, false, true))
        return;

    dec_inv_item_quantity(slot, item.quantity);
    you.add_gold(price);
    mod_msg = make_stringf("You sold %s for %d gold.", name.c_str(), price);
}

''')

start = src.find("ShopMenu::process_key(int")
if start < 0:
    raise SystemExit("Khong tim thay process_key")
insert("    case '$':", '''    case '=':
    case '#':
        if (can_purchase)
        {
            mod_msg.clear();
            if (keyin == '=')
                sell_item();
            else
                restock_shop();
            update_help();
            update_menu(true);
        }
        return true;
''', start=start)

path.write_text(src, encoding="utf-8")
print("Mod OK")
