# Wartales Modding Tool

*Create your personal experience*

> **OBT2: this is an open beta test.** It was checked on copies of the game files, but it has hardly been tried in real
> campaigns, so you may find mistakes, both in the tool and in the mods made with it. Copy the `save` folder, inside the
> game folder, before you play with a mod, and try the mod in a new campaign first. You use it at your own risk.

All my mods and tools are free, and always will be. If you fancy buying me a coffee, you are most welcome at
[my Ko-fi page](https://ko-fi.com/revolootin).

![The tool](docs/images/values.png)

Makes mods for [Wartales](https://store.steampowered.com/app/1527950/Wartales/) without writing code, by Revolootin. You
choose what to change, by the names you already know from the game, and it packs the mod into a small `res1.pak`. The
game's own files are never changed.

## What's new in OBT2

- **Model:** give an animal class the model of another of its kind, such as a Ferocious Wolf with the model of a Wolf.
- **Model size:** make any class bigger or smaller.
- **Quick settings:** they show the values already in a mod, whoever wrote it.
- **Reinforcements:** the enemies at the start and the reinforcements in each round are now two settings.
- **Fixed:** Strength of enemy groups multiplied more than it said.

The full list is in the [release notes](../../releases).

## What it does

- **Quick settings**: 97 of them, each one explained: enemies, money, travel, levels, prisoners, horses, minigames.
- **Edit values**: items, skills, statuses, traits, classes, recipes and rules, one by one or many at once.
- **Looks**: give an animal the look of another of its kind, or make any fighter bigger or smaller.
- **Something new**: duplicate what exists, put passive skills and traits together from effects, or make variations of
  weapons and armour.
- **Loot, shops and the map**: loot tables with the real chances, your items in the shops, your own champions and groups.
- **Starting groups, XP and texts**: who begins a campaign, the level limit, and names in the nine languages of the game.
- **Files**: unpack the .pak files, edit them with your own programs, and bring them back. Mistakes are shown with their line.

![Create from effects](docs/images/effects.png)

## Installing

You need Windows 10 or 11 (64-bit), Wartales, and the Microsoft Edge WebView2 Runtime, which Windows 11 and most
Windows 10 computers already have.

1. Download the zip from [Releases](../../releases).
2. Take the `WartalesModdingTool` folder out of it and put it wherever you like.
3. Open `WartalesModdingTool.exe`. It finds the game through Steam, or asks you for the folder.

The program is not digitally signed, so Windows may introduce it with some suspicion: choose **More info** and then
**Run anyway**. The code is here for anyone who would rather check first.

## Using it

Move a control in **Quick settings**, or pick something in **Edit values** and change its numbers. Then close Wartales and
click **Create res1.pak**. The **Guide** button explains the rest, and the zip has the same text as a PDF.

- One mod at a time: nearly every mod changes the same files, so put everything you want in one `res1.pak`.
- A `res1.pak` that is there already is only overwritten if you say so, and a copy of it is kept.
- A save that has something new of yours in it needs the mod. The tool warns you, and says how to free the save.
- After a game update, open your mod and create the `res1.pak` again.
- Your saves are never touched. The tool works offline and sends nothing anywhere.

## Found a mistake?

Please open an [issue](../../issues) with the version (OBT2), what you did, what you expected and what happened. If it is
about one mod, add its `mod.json`, from `Documents\Wartales Modding Tool\Mods`.

## Building it yourself

With Python 3.14 on Windows:

```
pip install -r requirements.txt
cd moddingtool
python build.py
```

The program is written to `moddingtool/dist`. The folder `chareditor/core` is the code of the
[Character Editor](https://github.com/revolootin/Wartales-Character-Editor) that this tool uses to read the game and to
check that the two get along.

## Licence

[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): share the tool and adapt it as you please, as long as you give credit to Revolootin with a link
to this page, do not make money from it, and publish your version under the same licence. See [LICENSE](LICENSE). What you
create with the tool is yours.

## Credits

By Revolootin, made with the assistance of AI tools: Claude (Anthropic) wrote most of the code.

Wartales and its content belong to their respective owners. This is an unofficial, non-commercial fan project, neither made
nor endorsed by Shiro Games.
