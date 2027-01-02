# Shop mod for DCSS 0.35.0: sell '=', restock '#', gamble '*',
# enchant '^', services '&', and item values in item menus.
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
for header in ["artefact.h", "cio.h", "item-prop.h", "item-use.h", "items.h",
               "makeitem.h", "mutation.h"]:
    if '#include "%s"' % header not in src:
        insert('#include "dgn-overview.h"\n', '#include "%s"\n' % header, after=True)

insert('    void purchase_selected();\n', '''    void sell_item();
    void restock_shop();
    void gamble();
    void enchant_item();
    void services();
    bool confirm(const string &question);
    string restock_key() const;
    int restock_cost() const;
    string mod_msg;
''', after=True)

insert('+ " put item on shopping list");\n', r'''
    if (can_purchase)
    {
        m += make_stringf("\n[<w>=</w>] sell an item  [<w>#</w>] restock (%d gold)",
                          restock_cost());
        m += "\n[<w>*</w>] gamble (100 gold)  [<w>^</w>] enchant  [<w>&</w>] services";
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
    make_spec_shop(old_shop.pos, old_shop.type);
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

static const int GAMBLE_COST = 100;
static const int HEAL_COST = 30;
static const int MAGIC_COST = 30;
static const int CURE_COST = 200;

bool ShopMenu::confirm(const string &question)
{
    more = formatted_string::parse_string(
        "<yellow>" + question + " (y/N)</yellow>\n");
    update_more();
    return yesno(nullptr, true, 'n', false, false, true);
}

void ShopMenu::gamble()
{
    if (you.gold < GAMBLE_COST)
    {
        mod_msg = make_stringf("You need %d gold to gamble.", GAMBLE_COST);
        return;
    }
    if (!confirm(make_stringf("Buy a mystery item for %d gold?", GAMBLE_COST)))
        return;

    // 1 in 10: a random artefact weapon, armour or jewellery.
    const bool lucky = one_chance_in(10);
    const object_class_type cls = lucky
        ? random_choose(OBJ_WEAPONS, OBJ_ARMOUR, OBJ_JEWELLERY)
        : random_choose(OBJ_WEAPONS, OBJ_ARMOUR, OBJ_JEWELLERY, OBJ_POTIONS,
                        OBJ_SCROLLS, OBJ_WANDS, OBJ_MISSILES, OBJ_TALISMANS);
    const int index = ::items(false, cls, OBJ_RANDOM, env.absdepth0);
    if (index == NON_ITEM)
    {
        mod_msg = "Nothing to offer right now.";
        return;
    }
    if (lucky)
        make_item_randart(env.item[index]);

    item_def item = env.item[index];
    destroy_item(index);
    item.pos = shop.pos;         // same state as a shop purchase
    item.link = ITEM_IN_SHOP;
    item.flags &= ~ISFLAG_IDENTIFIED;
    identify_item(item);

    you.del_gold(GAMBLE_COST);
    const string name = item.name(DESC_A);
    mod_msg = make_stringf("You got %s.", name.c_str());
    if (!move_item_to_inv(item))
    {
        copy_item_to_grid(item, shop.pos);
        mod_msg += " Your pack is full, so it is on the floor.";
    }
    mpr(mod_msg);
}

void ShopMenu::enchant_item()
{
    const int slot = prompt_invent_item("Enchant which item?",
                                        menu_type::invlist, OSEL_ANY);
    if (slot < 0)
        return;

    item_def& item = you.inv[slot];
    const bool weapon = is_enchantable_weapon(item);
    if (!weapon && !(item.base_type == OBJ_ARMOUR
                     && is_enchantable_armour(item)))
    {
        mod_msg = "That can't be enchanted any further.";
        return;
    }

    // 50, 100, 150, ... : the higher the plus, the higher the price.
    const int cost = 50 * (max(0, static_cast<int>(item.plus)) + 1);
    if (you.gold < cost)
    {
        mod_msg = make_stringf("You need %d gold for that.", cost);
        return;
    }
    const string name = item.name(DESC_YOUR);
    if (!confirm(make_stringf("Enchant %s for %d gold?", name.c_str(), cost)))
        return;

    if (weapon)
        enchant_weapon(item, true);
    else
    {
        enchant_armour(item, true);
        you.redraw_armour_class = true;
    }
    you.del_gold(cost);
    mod_msg = make_stringf("Enchanted: %s.", item.name(DESC_YOUR).c_str());
}

void ShopMenu::services()
{
    more = formatted_string::parse_string(make_stringf(
        "<yellow>[h] restore HP (%dg)  [m] restore MP (%dg)  "
        "[u] remove a bad mutation (%dg)  [other] cancel</yellow>\n",
        HEAL_COST, MAGIC_COST, CURE_COST));
    update_more();
    const int key = getch_ck();
    const int cost = key == 'h' ? HEAL_COST
                   : key == 'm' ? MAGIC_COST
                   : key == 'u' ? CURE_COST : 0;
    if (!cost)
        return;
    if (you.gold < cost)
    {
        mod_msg = make_stringf("You need %d gold for that.", cost);
        return;
    }

    if (key == 'h')
    {
        if (you.hp >= you.hp_max)
        {
            mod_msg = "Your HP is already full.";
            return;
        }
        inc_hp(you.hp_max);
        mod_msg = "Your HP is restored.";
    }
    else if (key == 'm')
    {
        if (you.magic_points >= you.max_magic_points)
        {
            mod_msg = "Your MP is already full.";
            return;
        }
        inc_mp(you.max_magic_points);
        mod_msg = "Your MP is restored.";
    }
    else
    {
        if (!you.can_safely_mutate()
            || !delete_mutation(RANDOM_BAD_MUTATION, "shop service",
                                false, true))
        {
            mod_msg = "There is no bad mutation I can remove.";
            return;
        }
        mod_msg = "A bad mutation was removed.";
    }
    you.del_gold(cost);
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
    case '*':
    case '^':
    case '&':
        if (can_purchase)
        {
            mod_msg.clear();
            if (keyin == '=')
                sell_item();
            else if (keyin == '#')
                restock_shop();
            else if (keyin == '*')
                gamble();
            else if (keyin == '^')
                enchant_item();
            else
                services();
            update_help();
            update_menu(true);
        }
        return true;
''', start=start)

path.write_text(src, encoding="utf-8")
print("Mod OK")

# Show the value of every item in item menus (inventory, drop, pick up, ...).
def patch(name, anchor, code, after=True):
    p = Path("crawl-ref/source") / name
    s = p.read_text(encoding="utf-8")
    if anchor not in s:
        raise SystemExit("Khong tim thay trong " + name + ": " + anchor)
    s = s.replace(anchor, anchor + code if after else code + anchor, 1)
    p.write_text(s, encoding="utf-8")

patch("invent.h", "    InvEntry(const item_def &i);\n",
      "    virtual string get_text() const override;\n")
patch("invent.cc", '#include "showsymb.h"\n', '#include "shopping.h"\n', after=False)
patch("invent.cc", "int InvEntry::highlight_colour(bool temp) const\n",
      r'''string InvEntry::get_text() const
{
    string result = MenuEntry::get_text();
    if (item->base_type != OBJ_GOLD && item->base_type != OBJ_ORBS
        && item->base_type != OBJ_RUNES && item->base_type != OBJ_GEMS)
    {
        const int value = item_value(*item, item->is_identified());
        result += make_stringf(" [%d gold]", value);
    }
    return result;
}

''', after=False)

print("Value display OK")
