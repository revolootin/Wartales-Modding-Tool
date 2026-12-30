# Wartales Modding Tool (OBT2)

**This is an open beta test.** It was checked on copies of the game files, but it has hardly been tried in real campaigns, so you may find
mistakes. Before you play with a mod, copy the `save` folder inside the game folder, and try the mod in a new campaign first.

Make your own mods for Wartales, as a small `res1.pak` that never touches the game's own files.

1. Open `WartalesModdingTool.exe`. It finds the game in your Steam library.
2. Move a control in **Quick settings**, or pick an item, a skill or a rule in **Edit values** and change its numbers.
3. Click **Create res1.pak** and choose where it goes.

**It also does this**
- **Quick settings**: 97 settings for enemies, money, travel, levels, prisoners, horses and minigames, each one explained. Keep the ones you use as a set, for any mod.
- **Loot tables**: make your own, see the real chance of each line, and choose which enemies, classes or chests use them.
- **XP table**: the XP of each level and of the professions, and a highest level of up to 60.
- **Starting groups**: the companions, professions, belongings and story of each company that a new campaign can begin with. Locked ones can be open from the start.
- **Many at once**: select a whole group, such as every weapon, and change them all in one step, give each one a recipe, or put them all in a loot table.
- **Model**: give an animal class the look of another of its kind, such as a Ferocious Wolf that looks like a Wolf, and make any class bigger or smaller.
- **Lists**: add or take out bonuses, attributes, ingredients, loot and the skills of a class.
- **Name and texts**: in the nine languages of the game.
- **Duplicate**: a new item, skill, status, title, recipe, loot table, class or faction, made from one that exists.
- **Variations**: the same weapon or armour with one more attribute, or with the skill of another, for one item or for many at once.
- **The map**: sell items in any of the 307 shops, put loot in the chests, and place your own champions and groups.
- **Create from effects**: a new passive skill or trait, put together from about a hundred effects of the game.
- **Files**: unpack the game's .pak files, edit them with your own programs, and bring them back into your mod. A mistake
  in the data is shown with its line.
- **Open a res1.pak**: see every change in it and go on from there. It has to be made for the version of the game you have;
  any other file is turned down with a message.
- **Save warning**: tells you when a change makes saves need your mod, why, and how to free them.
- **Character Editor check**: before the `res1.pak` is made, says whether the Character Editor opens with your mod.
- **Title screen message**: your own words in place of the warning about damaged files.
- **Guide**: explains how mods work, from the first one on.

**Good to know**
- The game's own files are never changed. It asks before it overwrites a `res1.pak` that is already there, and copies it to Backups first.
- A mod that you delete goes to the `Removed` folder, so you can still get it back.
- Your mods, the unpacked files and the backups are in `Documents\Wartales Modding Tool`.
- After a game update, open your mod and create the `res1.pak` again.
- Use one mod at a time: put everything you want in it. The tool only makes a `res1.pak`, and keeps the custom icons of the Character Editor: if they are in `res1.pak`, they move to `res2.pak`, and go back when you take the mod out.
- The game does not read a `res2.pak` without a `res1.pak`. If you delete `res1.pak` by hand and the custom icons are in `res2.pak`, rename that file to `res1.pak`.
- Close Wartales before you create, install or take out a `res1.pak`.
- The tool works offline: it sends nothing anywhere, opens no port and never touches your saves.
- A save that has something new of yours in it needs the mod. Take it off everybody before you stop using the mod.
- A save with a companion above level 15 may not open without the mod. Try a higher level limit on a copy of your save.
- To share a mod made by somebody else, ask its author first and give credit.
