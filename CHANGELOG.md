# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- Multiplayer, to build together: open a world to others from the pause menu, or run a server without a window with `--server`, and join by its address. Players see each other with their names, armor and what they hold, and chat with `T`. It is in creative and without mobs for now.
- In creative mode the inventory has the tabs of Minecraft: blocks and items by kind, a search by name, and the player's inventory, with a slot that destroys things.
- Clouds in three dimensions that drift over the land.
- Worlds have a picture in the list, and can be searched by name.
- A list of servers with their players and ping, and the worlds open in the network, found by themselves.
- Holding `Tab` shows who is playing, and the blocks that others break or place and their steps are seen and heard.
- The scrollbar of the creative inventory can be dragged.
- Discord shows what is being played, with nothing to set up; the config can name another Discord application.
- Mouse buttons given to the inventory, to throwing or to a hotbar slot work with the inventory open, and keys given to attacking or using click its slots.
- The options are in pages, as in Minecraft: Music & Sounds, Video Settings, Controls and Accessibility.
- The difficulty: Peaceful, Easy, Normal or Hard.
- A volume for each kind of sound, how often the music plays, and subtitles of what is heard.
- Sounds of the caves, heard in the dark now and then.
- Fast or fancy graphics, the most frames a second, VSync, the size of the interface, brightness, fewer particles, and how strong the distortion, the change of the field of view and the tilt when hurt are.
- Inverted mouse, the speed of the wheel, auto-jump, sneaking and sprinting held or toggled, no lightning flashes, and the speed of the panorama.
- A screen of key binds, in the controls, to give each action another key or mouse button.
- The field of view can be chosen in the options, from 30 to 110 degrees.
- The logo is made of blocks of cobblestone that stand out of the screen.
- A hit tilts the view for a moment, and a dead player sees the world a little on its side.
- Standing in a portal of the Nether makes the view swirl.
- A cactus pricks the player and the mobs who touch it.

### Changed
- The land appears more than twice as fast, and with fewer jerks: other processes make it while the game goes on.
- About twice as many frames a second in survival: the hearts, the food and the land are drawn with a few calls to the graphics card, instead of thousands.
- What can't be seen isn't drawn: caves under the ground and other places hidden behind blocks, nor the faces that look away from the player.
- The render distance can go up to 24 chunks, instead of 12.
- Much faster with many leaves, glass, ice or water in view: masses of leaves are only seen through in their three outer layers, and the light is worked out for each corner instead of each pixel.
- The game spends less time on each frame, above all on the clouds and the sky.
- The sky, the fog and the light are the ones of modern Minecraft: the sky fades towards the horizon, the sun rises and sets in a glow on its side, nights are blue and dim instead of black, and only the last stretch of land is hidden by the fog.
- The menus blur the world behind them, instead of covering it with dirt, and a new world is set up in two tabs.
- The hand, what it holds, punching, eating and drawing a bow look and move as in Minecraft, and the hand lowers to change what it holds and follows the view a little late.
- New worlds start with an empty inventory, without blocks or tools.
- What the player holds is the same at any field of view.
- The sensitivity of the mouse is a slider.
- Villages are new: side streets branch from the main ones and climb the hills a block at a time, around a square with a well and lamps. They have cottages, big houses with a chimney, a library, a smithy with a forge, a church with pews and a bell tower, a butcher's with a yard, small and big farms, market stalls and gardens, and they keep off snowy lands. Worlds finish the villages they already have as they began.
- The volumes of the music and the sounds are sliders, heard at once, also behind the pause menu.
- The world goes on behind the death screen.
- The camera, the player seen from outside and the mobs are drawn between ticks, by the real time of each one, so that they move smoothly.
- The sounds and music are the ones of Minecraft, read from your copy of it: each sound of the game plays its event, with one of its recordings picked at random, and the music fits the place and the mode. The sounds made from noise and tones are gone.
- PyCraft asks for the whole Minecraft folder instead of a jar, in a window with a folder dialog, and then the version if there are several. `--minecraft` and `--version` give them directly, and `--jar` is gone. A config with only a jar still works.

### Fixed
- With a wide field of view, the corners of the screen showed what is behind a wall next to the player.
- The buttons under the key binds could end below the screen: now the list scrolls.
- The arms and legs of the armor swing with the ones of the player.
- The cactus has its shape: its sides stand a pixel in, so that it no longer looks see-through at the edges.

## [1.0.0] - 2026-12-18

Everything of Minecraft 1.0: the Overworld with its biomes and buildings, the Nether, the End and its
dragon, redstone, enchanting, potions, and every mob.

### Added
- World seed support (`--seed`) and 128-block world height with sea level.
- Save/load system for world deltas and player state (`saves/<seed>/world.json.gz`, F5 to save).
- Creative/Survival mode toggle in menu (`--mode` CLI option).
- Basic survival stats: health, hunger, fall damage, void/respawn.
- Expanded block registry with Minecraft 1.0-inspired blocks (ores, logs, planks, bedrock, water, lava, wool, etc.).
- Larger jar texture atlas support (8x8) with legacy texture-name fallbacks.
- Terrain generation with bedrock layers, ores by depth range, water fill, and oak trees.
- Basic tools/items system (`pycraft/items.py`) with wooden/stone/iron/diamond starter tools.
- Survival mining progress bar, tool speed/requirement checks, and block drops into inventory.
- Stack-based hotbar inventory (counts, tool/block slots).
- Minimal inventory/palette screen (`E`) with creative item palette and survival crafting.
- Crafting: 2x2 in inventory and 3x3 when opening a crafting table block (right click).
- Basic crafting recipes (log->planks, planks->sticks, planks->crafting table, basic tool/furnace recipes).
- Tool durability (tools break after use).
- Minimal furnace block entity: right-click furnace to open, fuel+input smelting (cobble->stone, sand->glass, iron/gold ore->ingot), persisted in save.
- Day/night cycle (20 min), dynamic sky/fog color, and time shown in HUD; time persisted in save.
- Basic food items (apple, bread, porkchop) with right-click eating.
- Mineral drops (coal/diamond/redstone/lapis) and item stacks now merge correctly in inventory.
- More recipes: iron/diamond pickaxe, iron axe/sword, ingot blocks, sandstone, and extra furnace recipes.
- Minimal hostile mob spawns at night (away from torch light), simple chase/attack and daylight burn; torch block and recipe added.
- Survival block drops now spawn as collectible dropped items (simple pickup).
- Basic combat: hit hostile mobs with left click, tool damage/knockback, mobs drop porkchop on death.
- Simple held-item/hand visual in first person (block/tool/empty hand).
- Inventory/crafting UI upgraded to basic drag-and-drop (cursor stack, left pick/place/swap, right split/place-one), fixed 36-slot inventory layout, and furnace slot interactions.
- Survival balance pass: player hurt cooldown/attack cooldown, hunger-drain/regen tuning, sprint disabled at low hunger, lava contact damage, safer mob attacks.
- Basic block lighting: sky/block light sampling per face, per-face shading, and local light refresh when blocks/torches change.
- Hostile mobs improved a bit: zombie/skeleton variants, basic gravity/wall collision, different speed/damage, and simple drops.
- Minecraft-style GUI built from the jar: bitmap font, hotbar, hearts, hunger, item icons, container screens, tooltips and mining cracks (plain fallback without a jar).
- Scrollable creative palette with hotbar access, mouse wheel slot selection and `F3` debug info.
- Minecraft 1.0-style title screen with a rotating world, splash texts, world list, world creation (name, seed, mode), deletion, options and loading screens.
- Render distance, sensitivity and view bobbing are remembered.
- Textured zombies and skeletons with walking animation, textured hand, held items with arm swing, and dropped items drawn as the real block or item.
- Real light propagation: sunlight and torches spread block by block and are stopped by walls, with smooth lighting and corner shadows.
- The world darkens at night, with sun, moon and stars in the sky; torches give a warm light.
- 38 new blocks: colored wool, birch and spruce wood, stone bricks, plants, cobweb, sugar cane, jack o'lantern, note block, jukebox, dispenser, mushroom blocks and snow layers.
- 57 new items: food, dyes, materials, mob drops, and golden and diamond tools.
- Recipes are now a table (`pycraft/recipes.py`) that works anywhere in the grid and mirrored, with any kind of wood.
- Plants break with the block below them, and building over grass or snow replaces it.
- New worlds have plains, birch forests, deserts and snowy areas with their own trees and plants. Existing worlds keep their terrain.
- Blocks have a state (saved with the world): furnaces, dispensers and pumpkins face the player, and torches can hang from walls.
- Slabs, stairs, fences, gates, iron bars, glass panes, oak doors, trapdoors and ladders, with their recipes. Half-block steps are climbed without jumping.
- Chests with 27 slots, or 54 when two are joined, saved with the world.
- Beds: sleeping at night, with no monsters nearby, skips to the morning and sets where the player respawns.
- Caves, ravines and deep lava in new worlds; existing worlds keep their terrain.
- Sand and gravel fall when nothing holds them.
- Cows, pigs, sheep and chickens, saved with the world, and shears for wool and leaves.
- Creepers, whose explosions break blocks, and spiders, which climb walls and are calm by day.
- Water and lava flow, wash plants away and turn into rock where they meet. Buckets carry them, and a lava bucket is fuel.
- Swimming, currents, drowning and a murky view underwater.
- Farming: hoes, farmland that stays wet near water, wheat, pumpkins, melons and bone meal.
- Saplings grow into trees, cane and cactus get taller, and grass spreads over dirt.
- Redstone: wires, torches, levers, buttons, pressure plates and repeaters, which open doors, trapdoors and gates. Iron doors only open this way.
- Redstone lights TNT, which sets off the TNT around it.
- Experience from monsters, animals, ores and furnaces, with orbs, levels and a bar.
- The Nether: caverns over a sea of lava, with soul sand, gravel, glowstone and fires.
- Zombie pigmen, which only attack if one of them is hit, ghasts, magma cubes and blazes.
- Fireballs. Those of ghasts explode and can be hit back.
- Blaze powder and magma cream.
- Nether fortresses: bridges, corridors, blaze spawners, chests and nether wart, which grows on soul sand.
- Dungeons next to caves, with a monster spawner and chests.
- Lakes: ponds of water on flat land and pools of lava deep underground. Old worlds only get them where the player hasn't been.
- Slimes: they hop around deep underground in one chunk out of ten, come in three sizes and split when they die. The smallest ones are harmless and drop slimeballs.
- Squids: they swim in deep water by opening and closing their tentacles, dry out on land and drop ink sacs.
- Snowballs and eggs can be thrown. Snowballs push what they hit and hurt blazes; an egg sometimes hatches a chicken, or four.
- Snow golems: two blocks of snow with a pumpkin on top. They leave snow where they walk, throw snowballs at monsters and melt in the desert, the Nether, water and rain.
- Note blocks: right click raises them a semitone over two octaves, and a punch or a redstone pulse plays them. The block below picks the instrument: wood, stone, sand, glass or anything else. Colored notes rise from them.
- Jukeboxes and the eleven music discs. A disc goes in and comes out with a right click, and its tune, made up by the game, is heard less from far away. Discs are found in dungeons, and a creeper killed by a skeleton's arrow leaves one.
- More particles: torches smoke and flicker, redstone glows, fire smokes, lava pops, water and lava drip through ceilings, portals and spawners sparkle. Blocks crumble into bits of their texture when mined and broken, critical hits throw stars, and falling into water splashes.
- Dispensers: nine slots, and a redstone pulse throws one thing out of their front. Arrows, snowballs, eggs and splash potions fly, buckets pour or take up water and lava, and anything else drops.
- Wolves: packs in forests and snowy places that turn on whoever hits one of them. A bone tames one one time in three; then it wears a collar, follows its owner, sits down or stands up with a right click, heals with meat and bites what hurts its owner or what its owner hits.
- Music: now and then, one of six slow tunes made up by the game plays, with its own volume in the options. A jukebox playing silences it.
- Credits, from the options: they go up the screen under the logo, faster after pressing space.
- Biomes: forests of oak and some birch, snowy taigas full of spruce, extreme hills with steep slopes, and swamps just above the sea with pools, lily pads, and oaks hung with vines. Grass and oak leaves take the color of their biome. Worlds made before keep the land they had where the player has been; the new one fades in around it.
- Vines: climbable, gathered with shears and placed on walls. Lily pads float on still water and can be stood on.
- Third person: `F5` moves the camera behind the player, then in front, then back to the eyes. The player is drawn with the skin from the game, walking, looking up and down, swinging the arm and holding the item, and the camera comes closer when a wall is in the way. They wear their armor, of each material, their arms hang a little open and sway, the body follows the head when it turns too far or when walking, and crouching bends them forward.
- The seed `pruebas` (or `test`) makes a world to try everything: a flat square with chests holding every item, one of each block, redstone, a farm, animals, a pond with a boat, rails with minecarts, an enchanting table among bookshelves, a brewing stand, music, pistons, and lit portals to the Nether and the End. The player starts there with gear and 30 levels, and the bed by the chests is their home.
- Cave spiders: smaller than spiders, they go through gaps of one block and their bite poisons. They come only from the cages of mineshafts.
- The End: the portal of a stronghold leads to an island of end stone floating in the void, full of endermen, with ten pillars of obsidian around its middle. On top of each one, a crystal heals the ender dragon, which circles the island and now and then flies at the player, breaking what it meets. Blowing up the crystal that heals it hurts it. Once dead it rises and bursts, leaving a great deal of experience, the portal home and the dragon egg, which jumps away when touched. Going home through that portal shows the credits. Dying in the End brings the player home too.
- Strongholds: three in each world, deep underground 640 to 1152 blocks from the middle. Corridors and rooms of worn stone bricks, libraries, prison cells and store rooms with chests, and at the far end the portal room: twelve frames around a pool of lava, a few with their eyes, and a cage of silverfish. Eyes of ender, made from an ender pearl and blaze powder, fly towards the nearest stronghold and fall to be picked up again, or break; put in the frames, they light the portal. Silverfish hide in some of the bricks and come out when the block breaks or another one is hurt nearby. Old worlds get them too, moved away from the places the player knows.
- Endermen: tall and calm, they wander at night moving blocks around, until someone looks them in the eyes or hits them; then they come after you, teleporting. Arrows and thrown things never reach them, and water and rain hurt them. They drop ender pearls, which take you where they land, for a little damage.
- Oceans, rivers and beaches: wide, deep seas between the lands, rivers that wind across them and sand along the water. Far out at sea, rare mushroom islands of mycelium and huge mushrooms, where no monsters come and mooshrooms live: milk or mushroom stew from them, and five red mushrooms with shears, which turns them into cows.
- Weather: rain every now and then, snow in snowy biomes that covers the ground and freezes water, and thunderstorms with lightning that starts fires and turns pigs into zombie pigmen. Rain darkens the sky, puts out fires and keeps zombies and skeletons from burning.
- Maps: made of paper around a compass, they draw the land around you while you hold them, 1024 blocks across.
- Furnace minecart: give it coal and it pushes itself, and the carts in front, for three minutes.
- Leaves decay a while after their tree is cut, and may drop saplings and apples.
- Mushrooms spread slowly in the dark, and bone meal turns them into huge ones.
- Suffocation: a full block around the head hurts, as when sand falls on it.
- Hunger as in 1.0: food also fills a hidden saturation, and walking, sprinting, jumping, mining, fighting, getting hurt and healing tire you. Rotten flesh and raw chicken may give the Hunger effect, and spider eyes poison.
- Boats: they float, go where the rider looks with `W`, and break into planks and sticks if they crash fast.
- Compass, which points to the world spawn, and clock, which shows the sun and the moon. Both spin in the Nether.
- Fishing rod: cast it on water, wait for the bobber to dip, and reel in a fish.
- Signs, on the ground or on a wall, with four lines of text.
- Cake, eaten a slice at a time, and milk: fill a bucket at a cow; drinking it takes away every effect. Buckets used in a recipe stay in the grid.
- Pistons and sticky pistons: redstone makes them push up to 12 blocks, and whatever stands there; sticky ones pull one block back.
- Rails, powered rails and detector rails, which join each other into curves and slopes as they are placed.
- Minecarts to ride or push, and minecarts with a chest. Powered rails speed them up or stop them, and detector rails give power while one is on them.
- Abandoned mineshafts deep underground, with wooden supports, rails, cobwebs, spider cages and chests.
- Villages on plains and deserts: a well, roads, houses, farms, a smithy, a library, a church and lamp posts, with villagers who stay near their homes.
- Old worlds get the new buildings only away from the places the player already knows.
- Brewing stand and the potions of Minecraft 1.0: swiftness, slowness, strength, weakness, healing, harming, regeneration, poison and fire resistance, also long, strong and splash.
- Glass bottles, fermented spider eyes and glistering melons. Golden apples regenerate health.
- Monster spawners and chests with random loot. Worlds saved before get these buildings only away from the known terrain.
- Nether portals: a 4x5 obsidian frame lit with flint and steel. One block there is eight in the open world, and both worlds are saved.
- In the Nether water boils away, lava runs further and beds explode. Soul sand slows you down.
- Fire: light it with flint and steel. It spreads, burns wood, leaves and wool, and lights TNT. Lava starts fires too.
- Mobs, the player and things on the ground burn in fire and lava, and water puts them out.
- Fire Aspect, Flame, Fire Protection and Aqua Affinity.
- Enchanting table with bookshelves, and 17 enchantments for tools, swords, armor and bows.
- Death screen. Everything you carry stays where you died, with part of your experience.
- Items and experience on the ground are saved with the world.
- Bows and arrows: hold the right button to draw, and pick up the arrows that miss.
- Leather, golden, chainmail, iron and diamond armor, with its slots, bar and wear. Chainmail can't be crafted.
- Sound for steps, blocks, mobs, doors, chests, redstone, water, explosions and menus, made by the game, with a volume option.
- Sneak with `Shift`, pick blocks with the middle button, throw items with `Q`, hide the interface with `F1`, take screenshots with `F2` and go full screen with `F11`.
- Shift click, number keys and `Q` in every inventory window.

### Changed
- PyCraft now needs a version of Minecraft to run: the bundled `texture.png` and the `--no-jar` option are gone. From a terminal it asks for one, by number or by path; `--jar` gives it directly; without either, it says so in a window and doesn't start.
- Lava hurts more, mining under water is slower, and mobs that die burning leave their drops.
- Skeletons carry a bow and shoot from a distance instead of hitting.
- Mobs move less stiffly: they turn and speed up gradually, look at the player or around, and fall over when they die.
- Easier fights: hits throw mobs back, fists do 2 points of damage, and hitting while falling or sprinting does more. Monsters push the player too.
- Controls like Minecraft's: sprint with a double tap of `W` or `Ctrl`, fly with a double tap of `Space`, and hold the buttons to keep placing, breaking or eating. `Tab`, `F5` and `V` are gone; the world is still saved with `Esc`.
- Minecraft's walking, sprinting, flying and falling speeds, with some inertia, and its reach and field of view.
- Dropped items fall, slide and are carried by water.
- Exact collisions and aiming for blocks of any shape; jumps reach 1.25 blocks, as in Minecraft.
- Breaking a chest or furnace drops its contents, tools keep their wear when moved or picked up, and what doesn't fit in the inventory stays on the ground.
- Monsters appear wherever it is dark, also in caves by day.
- Gold ore needs an iron pickaxe.
- Tall grass gives seeds instead of wheat. Cane needs water next to it, and saplings need grass or dirt.
- Mobs flash when hit, float in water and can't be hit through walls.
- Items on the ground are no longer lost when the player dies.
- Torches on the floor fall when the block below is removed.
- Thin lines of another texture no longer show between blocks.
- Chunks load a few milliseconds per tick, nearest first, instead of freezing the game when crossing a border; distant chunks are unloaded.
- Only the 16x16x16 sections inside the camera's view are drawn, and terrain, light and meshes are much faster to build (numpy is now required).
- Blocks can no longer be placed outside the 128-block world height.
- `--seed` and `--mode` skip the title screen; without them the game starts on it.
- The escape menu is now a pause screen that saves and returns to the title.
- New worlds spawn on dry land.
- Block textures now use the jar properly: biome colors from its colormaps, tinted grass sides, cut-out leaves/glass, crossed plants, a real torch, furnace/crafting table fronts and translucent water.
- Only visible block faces are drawn, and shadows near open sky are softer.
- Texture coordinates are resolved lazily to support fallback (4x4) and jar (8x8) atlases.
- Menu now includes mode and save-and-quit actions.
- Block breaking in survival now requires holding left click and respects tool rules; creative remains instant.

### Fixed
- Explosions no longer drop whole leaves while holding shears.
- The camera is at Minecraft's eye height (1.62 blocks) instead of 1.25.
- Starving costs half a heart every four seconds and stops at the last half heart, instead of killing in a third of a second.
- World generation no longer clears the light cache for every block (much faster startup and exploration).
- `--seed` now changes the generated terrain, not only the save folder.
- Right-clicking an inventory slot no longer crashes or moves an extra item into the crafting grid/furnace.
- Failed saves are reported in the terminal and HUD instead of being silently ignored.
- Saved torches and other light sources light their surroundings again after loading.
- Blocks missing from the 4x4 fallback atlas show stone instead of a random tile.
- Loading a save keeps tool durability and empty inventory slots.
- Using up a stack no longer shifts the other hotbar slots, and empty slots can be selected.
- The camera can be moved while holding a mouse button.
- Opening a menu with a movement key held no longer leaves the player walking.
- Closing the window saves the world; if saving fails, the game asks before quitting.
- A damaged save is reported instead of being replaced by a new world.
- Mobs are aligned with the block grid, no longer pass through walls, and hop over one-block steps.
- Axes can be crafted, in either orientation.
- Blocks can be mined and placed through water and lava.
- Hostile mobs burn in sunlight (not next to torches), with flames, unless they are in the shade or in water.
- View bobbing sways around the player's head instead of the world origin, follows the distance walked, and stops in the air or against walls.

## [0.1.0] - 2026-12-15

### Added
- Initial voxel game with infinite procedural terrain, menu, and inventory.
- First-person movement with jumping, collision, sprinting, flying mode, and view bobbing.
- Block breaking/placing and a hotbar with number-key selection.
- Escape menu with resume, render distance, sprint toggle, block selection, and quit.
- Modular project structure (`pycraft/` package) with an ID-based block registry.
- Leaves block and texture loading from a local Minecraft jar (with `texture.png` fallback).

### Changed
- Translated UI to English and documented the menu.

### Removed
- Removed the alternate texture.
