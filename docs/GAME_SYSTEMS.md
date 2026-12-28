# The standard systems of every game

What every game from DEX should have, what it has today, and what is built next. The data stands in
`server/game_systems.json`: 155 systems, 14 kinds of games, 10 general decisions, 61 bundles of work. **This is the
plan, and since step 39 the talk, the plan of a build and the screen read it** (`server/standards.py`). Seen on 2026-12-23 in the code of master and in one finished game, Example Game, and read through
once more by a second reader.

## 1. The first page

### What every game gets today

- **Start and menus:** a loading page, a main menu with a living view of the game, pause, a page for the result, F11 for full screen,
  sound sliders, the list of keys on H.
- **Picture and sound:** real models that move and make their sounds, ground, light, weather, explosions, and one piece of music where the shelf
  has a fitting one; the finished game was silent.
- **Afterwards:** DEX plays the game itself, looks at the photos and repairs; two films; a report; one file to pass on;
  changes by chat with a way back; the archive. The packing also writes a list of credits since a short time; no finished game has shown it yet.

### What is missing, most noticeable first

| | What a player notices | Step |
| --- | --- | --- |
| 1 | Mended, but not live yet: the game needs a Microsoft file it does not bring, so on another PC it may not start. No icon, no version | 36 |
| 2 | Pause, restart and the way back can go wrong in games from before: each had its own. New ones get them from the host (built, not live) | 37 |
| 3 | Games from before have few settings, and forget how loud it is and full screen at the next start. New ones have a whole page and keep every choice (built, not live) | 38 |
| 4 | Games from before have a plain first minute: a dark plate, ordinary letters, silence, and they run on when one looks away. New ones open with a picture, a name drawn for them and a living view (built, not live) | 41 |
| 5 | In games from before nobody has ever seen a second level open by winning, and after the last one nothing comes. In new ones winning has its moment and opens the next one, and the last win leads to an ending (built, not live) | 42, 44 |
| 6 | Games from before have no Continue. New ones have it as soon as there is something to go on with, and it says where it leads; a long game such as a farm is there again as it was left (built, not live) | 43, 49 |
| 7 | 22 to 35 pictures a second, stops of up to 6 seconds, and nothing to turn down | 47, 51 |
| 8 | No easy, normal, hard | 52 |
| 9 | In the version that is live, cards, chess and a butterfly story get the screen of an adventure, and wishes DEX cannot fill are found out only after the yes. Both are mended, but not live | 39, 40, 45 |
| 10 | Everything that is no battle is written from nothing, and the shelf for finished pieces holds only one so far: finding the way | 54 and on |

### The order

| Stage | Steps | What the owner gets |
| --- | --- | --- |
| Every game is whole | 36 to 48 | Whatever the kind: it starts everywhere, has working menus, settings, levels, Continue and an ending, the talk promises only what comes, and the game may be given to friends |
| Every game is polished | 49 to 53, 92, 93 | Long games save themselves, small scenes, an opening for each map, three strengths, helps, wishes about numbers at once, a place for each player |
| Places and handling | 54 to 66 | Nobody gets stuck or walks through walls; finished views; fuller places; controller, keys, larger text, one language |
| Kinds of games | 67 to 83, 94 to 96 | Board, cards, stories, flying, fighting, things that break, sneaking, role play, people who remember, puzzles, racing, building, farm, casino |
| What comes last | 84 to 91 | Examples for the writing AI, other views, rooms, jumping, tools for the owner, big battles, falling things |

The numbers are items of the [roadmap](ROADMAP.md). 92 to 96 were written down later and keep their numbers; their place in section 5 says when their turn comes. Steps that touch the talk (39, 40, 45) and steps that touch the game can run side by side.
A kind of game can be pulled forward when the owner wants one next: the last column of the table of kinds in section 4 names the steps it cannot do without,
and the column "after" in section 5 what has to be finished before a step begins.

**About the sizes.** One or two days mean working days of one person, to compare the steps with each other. They are guesses from reading the code
and no dates: with several helpers side by side the whole archive of games (item 33) was made, attacked, repaired and joined on one day. Likely to
be larger than they say are 63 (all examples and hints ask for keys
today), 71 and 86.

**Before a game leaves the house.** Step 48 was the last one, because no player notices it. It now ends the first stage. The licence of the shop Fab, from
which the desert houses, ruins and explosions come, demands that whoever gets a game is kept from taking the models out (its section 4c, as a
layman reads it). Built on 2026-12-25, not live: every new build closes them in one file that only the game reads
([LICENSING.md](LICENSING.md), section 6). A game from before stays for the owner alone until it is built again, and its report says so.

## 2. The words

| Word | How many | Meaning |
| --- | --- | --- |
| in every game | 10 | The host or DEX brings it, nobody has to do anything |
| ready, must be used | 13 | A finished piece that the writing AI has to call |
| only told | 36 | The AI is told to write it itself each time |
| on the shelf, not connected | 5 | It exists, but nothing uses it for a new game |
| built, not live | 49 | Finished and tested, but no finished game has shown it yet |
| coming | 0 | Being built right now in another branch |
| missing | 42 | Not there |

This counts for Bevy, the engine the Studio builds with. Godot has 15 of these ready and 40 only told. For Unity and Unreal the Studio writes
no whole games. The state for each engine stands in the data.

"It exists" means: a finished game really has it and it works for the player. A line in an instruction to the writing AI does not count.
What was only read in the code and never seen by a player says so in its row. No finished Godot game was looked at.

## 3. All systems

"Many" are four kinds of games or more; the data names them. The step is the item on the roadmap. One finished game was looked at.
29 gaps were seen there, 92 follow from the code, and 34 are marked "Expected": nobody has seen them, they are what happens when a writing AI
makes such a thing from nothing.

### 1. Core

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| Program start, window and full screen | every game | built, not live | Nothing in a new game any more: it opens on the whole screen, F11 makes a window that fits, and the choice is there again at the next start. | 36 |
| Loading page | every game | built, not live | Nothing in a new game any more. A game from before shows a dark plate with its name, and its window is black for the first seconds. | 41 |
| The way through the game: title, play, pause, end, again | every game | built, not live | Nothing in a new game any more. Games from before keep their own way through the pages. | 37 |
| Pause when the window loses the focus | every game | built, not live | Nothing in a new game any more. Games from before run on, and their noise too. | 41 |
| Mouse pointer caught in play, free in menus | many | built, not live | Nothing in a new game any more. In a game from before the pointer can leave the window in the middle of a fight. | 41 |
| A word when something breaks | every game | built, not live | Nothing in a new game any more. When the driver takes the whole program along or the game hangs, the next start says it. | 61 |
| Remembering between two starts | every game | built, not live | Nothing in a new game any more: opened levels, best results, settings, the first steps and the way back are kept by the host. What else a game keeps is up to its coder, and in games from before all of it. | 43 |
| Saving a running game by itself | many | built, not live | Nothing in a new game any more: a farm, a journey or a story is there again as it was left, and a power cut costs the last few minutes at most. In games from before two hours of farm are gone after closing. | 49 |
| Playing with a controller | many | missing | The menus obey a controller up to Start, and then it is dead: worse than none at all. | 64 |
| All numbers of the game in one place | every game | only told | Nothing at once. But a wish such as 'a bit easier' needs a whole repair, so no game is ever really tuned: about 800 numbers lie in nearly every file of the finished one. | 92 |

### 2. Menus

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| Title page | every game | built, not live | Nothing in a new game any more. A game from before has its name in ordinary letters over a dim map, and silence. | 41 |
| Continue | every game | built, not live | Nothing in a new game any more: who comes back finds Continue first, with the name of the level it leads to; who is new does not see it. In games from before every start begins at the beginning. | 43 |
| Several save places | many | missing | The daughter plays over her father's farm. | 53 |
| A name of one's own | many | missing | Nobody can type a name: the screen has no field for writing. Two players at one PC are 'one' and 'two'. | 53 |
| Settings page | every game | built, not live | Nothing in a new game any more; how much the picture asks of the PC and larger text follow with their own steps. In games from before there are two volumes and full screen. | 38 |
| Settings are remembered | every game | built, not live | Nothing in a new game any more. Games from before start loud and small again each time. | 38 |
| Pause | every game | built, not live | Nothing in a new game any more. In games from before a clock or a sound can run on. | 37 |
| A question before something is lost | every game | built, not live | Nothing in a new game any more. In games from before one slip of the mouse still costs the round. | 37 |
| Winning and losing pages | every game | built, not live | Nothing in a new game any more: a short moment comes before the page, and one button is the right one. In games from before the page simply opens. | 44 |

### 3. Screen

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| The screen while playing | every game | ready, must be used | Nothing in a new game any more: the screen is designed before the first line of code. A game from before keeps its screen, without the names that mean nothing. | done |
| Messages, key hints and marks | every game | ready, must be used | Nothing that a player misses in short games. | done |
| A short explanation when one points at something | many | missing | One sees 'Jam' on the screen and has to try it to know what it does. | 93 |
| Speech box with name and answers | many | ready, must be used | A sign instead of a face, and at most four lines of text. The finished game never uses it. | 72 |
| The first minute teaches the game | every game | built, not live | Nothing in a new game any more: three to five small steps, each with its key as a sign, gone when done, and a line in the settings brings them back. In games from before the piece that shows them is written anew each time. | 43 |
| List of keys to look up | every game | built, not live | Nothing in a new game any more: the list opens from the pause, from the settings and with H. In games from before with H only. | 38 |
| The rules of the game | many | built, not live | Nothing in a new game any more: the rules, how to play and the story so far are pages one opens from the start page and from the pause. A game from before gets them with its next repair. | 67 |

### 4. Sound and music

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| Sounds of the world | every game | in every game | Good. Built, not live: a wooden click is wood, two knocks knock twice, a place makes no sound of its own, and a wrong one is exchanged by itself. What nobody recorded stays silent and is named in the report. On a street steps still sound like the earth around it. | done |
| Volume for each kind of sound | every game | built, not live | Nothing in a new game any more. Games from before have two sliders and full volume at every start. | 38 |
| Sounds of the menus | every game | in every game | Clicks yes; moving from button to button is silent. Opening and closing sound only where the coder thought of it, as in the finished game. | 58 |
| Music for each moment | every game | ready, must be used | One piece plays by itself where the shelf has one; the title, the fight and the end have to be called for. Modern war, sport, merry games, Wild West, pirates and Asia have none, and so the finished game was silent. | 58 |
| Spoken voices | Story, Role play and adventure, Action and battle | missing | Everybody is silent, one reads. | later |

### 5. Figures and vehicles

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| People and animals move naturally | many | in every game | Nobody jumps, rolls, picks something up, carries or swims, although the recordings for most of it are owned. | 62 |
| Wheels, tracks, rotors and turrets | many | in every game | Nothing a player misses. | done |
| The figure you steer on foot | many | only told | Expected: Written from nothing each time: stiff or slippery, and it catches on corners. | 56 |
| Choosing one's own figure | many | missing | Everybody plays the same knight. A page with the words 'Blue, Red, White' can be drawn, but nothing one sees would change. | 53 |
| Jumping and rolling | Jump and run, Role play and adventure, Action and battle | missing | Space does nothing. A jump-and-run cannot be made properly. | 88 |
| Driving a car, tank, boat or cart | Racing, Action and battle, Farm | only told | Expected: A race car that slides like a box on rails. | 79 |
| Flying as a drone, plane, bird or butterfly | Story, Action and battle, Jump and run | only told | Expected: Written anew each time, no fluttering. A butterfly would slide without beating its wings. | 73 |
| Getting in, getting out, riding | Action and battle, Role play and adventure, Farm | missing | No horse, no car to get into. | later |

### 6. Views

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| A picture with light, shadow and fog | every game | in every game | Nothing by itself; dark maps see light and mood. | done |
| View from above | many | only told | Expected: Feels a little different in every game, and some movements are missing. | 57 |
| Camera behind the player | many | only told | Expected: Suddenly one sees the inside of a wall, or loses the figure behind a house. | 57 |
| View through the eyes | Action and battle, Survival and horror, Story | missing | The mouse hits the edge of the screen, and nothing shows that one has hands. | 85 |
| View from the side | Jump and run | only told | Only a recipe in words, and without jumping there is little to show. | 85 |
| View onto a table | Board game, Card game, Casino | built, not live | Nothing at the finished table any more: a warm room with a lamp, a window and furniture along its walls, and somebody sits opposite with the hands on the table. | 68 |
| Speed of the view, up and down swapped | many | built, not live | Nothing in a new game whose view turns with the mouse. A gamepad does not feel these two lines yet. | 38 |

### 7. World

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| Ground, roads, plants, horizon and edge | many | ready, must be used | At the edge one simply stops. Large bare stretches are possible. | 59 |
| Mood of light for each map | every game | ready, must be used | In a new game night, rain and shade stay readable. In games from before one can hardly find one's own people in a rainy city. | 59 |
| Day turns into night | many | ready, must be used | Nobody moves the time by himself, so it stands still. | 82 |
| Weather | many | ready, must be used | In a new game the rain is lighter. On a clear day the air is still empty. | 59 |
| Sea, rivers and lakes | many | ready, must be used | The open sea is there: waves, shore, boats, things that float. No river, no lake, nobody swims, and the maps of the host have no shore. No finished game has the sea yet. | 54 |
| Inside houses | many | missing | Every house is a closed block. Detective, horror and dungeon games lose half their places. | 86 |
| Hills, stairs, bridges, upper floors | many | missing | No castle with stairs, no mountain, no tower. | later |
| Passers-by and animals | many | ready, must be used | People wander, nobody seems to have a job. | 59 |
| Laying out a place that makes sense | many | only told | One rock 81 times, one crate 38 times, and an airfield of bare sand. | 60 |
| Change to the next map | many | missing | One clicks 'Next map' and the game seems to hang. | 51 |
| Big worlds that load while you walk | Role play and adventure, Survival and horror | missing | An open world becomes a few small places. | later |

### 8. Physics and touching things

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| Nobody walks through walls | many | only told | Expected: A soldier walks through a truck, a shot goes through a house. | 55 |
| Things that fall, roll and bounce | many | missing | No bowling, no football or other sport, and dice only show a number. | 91 |
| Things that break | many | only told | The seven fuel tanks of the finished game burst well, because somebody wrote that by hand for them. Its walls, crates and houses stand through every shot. | 94 |
| Walk up, see the key, pick up or use | many | only told | Expected: One does not know what can be touched, and things just vanish. | 62 |
| Doors, gates and switches | many | missing | No locked treasure room, no lever. | 87 |

### 9. Rules and mechanics

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| Turns and legal moves | many | built, not live | Nothing at the finished table any more: what is not allowed does not light up and says why, and a move can be taken back. | 67 |
| The board and its pieces | Board game | built, not live | Nothing at the finished table any more: squares that lead on shine, pieces glide, and what was taken lies in rows beside the board. | 69 |
| Playing cards: deck, piles, dealing | Card game, Casino | built, not live | Nothing at the finished table any more: a deck is shuffled fairly, dealt and counted, and nobody is handed what he may not see. | 70 |
| A hand of cards on the screen | Card game, Casino | built, not live | Nothing at the finished table any more: a fan of real cards that rise under the pointer, are clicked or dragged and can be made larger in the settings. | 71 |
| Luck: dice, shuffling, chance | every game | ready, must be used | The number just appears; no die is seen rolling. | 70 |
| Selecting units and giving orders | Strategy | only told | Expected: Selecting feels different in every game; groups and boxes may be missing. | 75 |
| Faster, slower, stop and give orders | Building and managing, Strategy, Farm | missing | Expected: One waits for the harvest, or watches a battle that is won already. | 81 |
| Unseen parts of the map stay dark | Strategy | missing | One sees everything at once. | later |
| Puzzle levels that can be solved | Puzzle | only told | Expected: One of the levels has no solution, and nobody notices. | 78 |
| Racing rules | Racing | only told | Expected: Shortcuts count as laps, the place jumps, rivals hang on a corner. | 80 |

### 10. Things and equipment

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| Things to find and carry | many | only told | Expected: Things vanish when the bag is full, or it is empty the next day. | 76 |
| Equipment that changes you | Role play and adventure, Survival and horror, Action and battle | only told | Expected: A new sword in the list, the old one in the hand. | 77 |

### 11. Fighting

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| Health, damage, healing | many | only told | Expected: Uneven fights: one shot kills, or an enemy never falls. | 74 |
| Weapons: aim, shoot, strike, reload | many | only told | Expected: Weapons feel unfinished and different from game to game. | 74 |
| Special abilities with a waiting time | many | only told | Expected: They look good in the finished game. In another one an ability can show ready and do nothing. All spells look alike. | 74 |
| Effects that last: poison, fire, faster, slower | many | only told | Expected: One is slow and does not know why or for how long. Two boosts together make one absurdly fast. | 74 |

### 12. Opponents and other minds

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| Enemies and people that think | many | only told | Expected: In one game the guards are clever, in the next they stand around. | 75 |
| Not being seen | Action and battle, Role play and adventure, Survival and horror | only told | Expected: Every sneaking game gets a meter for noise and invents its own rule for it. One is seen at once or never, and cannot tell why. | 95 |
| Finding the way without getting stuck | many | ready, must be used | On the shelf as the package ways, and nobody is under way for ever. A trial copy of the drone game changed to it by DEX itself showed it: in the fight 23 of 24 tanks arrive in the ruined city (19 with its own steering) and none stands longer than 6 seconds. Tanks still wait for their turn at bridges and in places for one, and one tank of 48 stood for 13 seconds between houses in another trial. No finished game of an owner has it yet. | 54 |
| Companions and pets | many | only told | Expected: The dog is stuck behind a fence and gone. | 75 |
| People with a day | many | missing | Expected: At midnight all villagers stand on the market place as if it were noon. | 96 |
| Rhythm: waves, surprises, a big finish | many | only told | Usually good. But the finish was never seen: 16 of 17 test rounds ran out of time. | 75 |
| A computer opponent for board and cards | Board game, Card game | built, not live | Nothing at the finished table any more: they think in three strengths beside the picture and know only what they may know. | 69 |

### 13. Quests and stories

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| Tasks and quests | many | only told | Expected: One forgets what one was doing; the journal page is one line of text. | 77 |
| Conversations that remember | Role play and adventure, Story, Farm | only told | Expected: People say the same sentence each time, or a talk cannot be left. | 72 |
| People remember what one did | many | missing | Expected: One saves the village and is greeted like a stranger; one brings flowers for a year and hears the sentence of the first day. | 96 |
| A story with decisions and endings | Story, Role play and adventure | only told | Expected: A chain of tasks, and at the end 'You win, time 12:30'. | 72 |
| A story told in pictures | Story | missing | Only speech boxes over the field. | later |
| Free talk with people in the game | Role play and adventure, Story, Online world | missing | People say lines that were written before. | later |

### 14. Making and building

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| Making things from things | Survival and horror, Farm, Role play and adventure | only told | Expected: Made although something is missing, or paid for twice. | 81 |
| Placing and improving buildings | many | only told | Expected: Houses stand inside each other or block the only way. | 81 |
| Resources, workers and stores | many | only told | Expected: One drowns in wood or waits for stone for ever. | 81 |
| Growing, animals, days and seasons | Farm | only told | Expected: Plants jump from seed to ripe, winter looks like summer. | 82 |

### 15. Money

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| Money, prices, shops | many | only told | Expected: After ten minutes one can buy everything, or nothing ever. | 76 |
| Bets with play money and honest odds | Casino | only told | Expected: No stake to choose, wrong payouts, doubt whether it is fair. | 83 |

### 16. Playing together

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| An honest answer about playing together | every game | built, not live | Hardly anything: a wish for other players is answered at once with what there is instead, in English and German. Said in a very unusual way it can still be missed. | 39 |
| Two people at one PC | many | built, not live | Nothing at the finished table any more: two take turns at one screen, the view goes round to whoever is to move, and hidden cards are covered while they change seats. | 69 |
| A few friends over the internet | many | missing | One plays alone. | later |
| An online world with thousands of players | Online world | missing | Nobody else is there. | later |

### 17. Progress

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| One map or level after the other | every game | built, not live | Nothing in a new game any more: winning opens the next one, and it is still open after closing. In games from before each one opens its maps in its own way. | 42 |
| Coming back after a loss | many | only told | Expected: One comes back in the middle of the enemies, or one mistake and the whole place begins again. | 52 |
| Best results | many | built, not live | Nothing in a new game any more. Games from before praise a new best time or forget it, each in its own way. | 42 |
| Growing stronger | Role play and adventure, Survival and horror | only told | Expected: One does not grow, or cannot be beaten after an hour. | 77 |
| Medals and collections | every game | missing | Nothing left to do after the first win. | 52 |
| Easy, normal, hard | many | missing | Too hard for the grandson, too easy for the father, and nothing to turn. | 52 |

### 18. For everybody

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| Changing the keys | every game | missing | Left-handed players have no way out. On a French keyboard the keys lie right, but the screen shows the wrong letters. | 63 |
| Shaking, flashes and blood off | every game | built, not live | Nothing in a new game any more. Games from before shake and flash for everybody. | 38 |
| Size of the text | every game | missing | Father cannot read the small lines on the television. | 65 |
| Colours for people who mix up red and green | every game | only told | One man in twelve sees friend and enemy in nearly the same colour. | 65 |
| Language | every game | missing | 'Einstellungen' beside 'Resume'. | 66 |
| Important sounds as words | every game | missing | Deaf players miss an alarm. | 66 |
| Helps for those who find it too hard | many | missing | A child or an older player gives up on the first map and never sees the others. | 93 |

### 19. Showing it

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| Explosions, fire, smoke, sparks, magic | every game | ready, must be used | Little. | being made |
| Showing what was won | every game | missing | In the finished game soldiers cheer and one line names the opened map, all of it written by hand. The next game has none of it. | 52 |
| Small scenes inside the game | every game | missing | Big moments happen unseen somewhere on the map. | 50 |
| Opening of each map | many | missing | One does not know what it is about and misses the good look at the place. | 51 |
| An ending | every game | built, not live | Nothing in a new game any more. Games from before stop after their last map without a word. | 44 |
| Fly-through and trailer | every game | in every game | Nothing in the game itself. | done |

### 20. DEX's own tools and tests

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| This list, read by the chat, the plan and the test | every game | built, not live | Nothing one sees at once: the plan of a build now covers what its kind of game needs. Whether the finished game has it is not proven yet. | 39 |
| A recipe for each kind of game | every game | built, not live | Nothing any more in the talk, on the page and in the plan. How well each kind then plays is the matter of its own steps. | 45 |
| Examples and know-how per kind for the writing AI | every game | on the shelf, not connected | Everything that is no battle is weaker, and nobody tells the owner why. | 84 |
| The shelf of finished systems | every game | built, not live | Nothing any more: DEX counts after every part whether a system from the shelf is used, takes an unused one out again, and notes what the next game could use. | 54 |
| What DEX owns, looked up before the yes | every game | built, not live | A few things are nowhere on the shelf (docs/CAST.md lists them), and what DEX tells about the models is English in a German talk too. A boy is a boy, a planet is a planet, one person has one look, whom nobody sees gets no model, and the stove and the mugs that a place names are fetched. On a busy PC the search can take a minute; then the talk ends without it and what is missing is told on the page. | 40 |
| Does it fit into one build | every game | built, not live | Nothing any more. How much a build can hold is a guess from one finished game. | 40 |
| The yes waits until nothing is open | every game | built, not live | Nothing any more: what is open comes as one question with a proposal, and there is always a way on. | 39 |
| Rules proven by many quick rounds | many | built, not live | Nothing for a game at the finished table any more. Rules that a game writes without it are only proven by its own tests. | 67 |
| Test door, closed for players | every game | in every game | Nothing. | done |
| Test player and strict judge | every game | built, not live | It cannot tell a puzzle without a way from a hard one when the game offers no right move, and it never tries the whole screen. A game that turns its pages itself is only started, not gone through. | 46 |
| Look round for the owner | every game | on the shelf, not connected | The owner has to win map one and two to see map three. | 89 |
| Report to the owner | every game | built, not live | Nothing any more about the file one passes on. It also says whether a friend may have it. | 36 |
| Wishes after the game is finished | every game | in every game | Nothing. | done |
| Archive of games | every game | in every game | Nothing. | done |
| Log file | every game | built, not live | Nothing in a new game any more. Sending it to the maker with one key is a step of its own. | 61 |
| Report a problem | every game | missing | Friends say 'it was broken somehow'. | 89 |
| Picture of the game for the player | every game | missing | One takes the tools of Windows instead. | 89 |
| Inspector and console for programmers | every game | on the shelf, not connected | Nothing. | later |

### 21. Speed

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| Speed is measured | every game | in every game | At 22 to 35 pictures a second the limits found nothing wrong. While the PC is busy they say nothing at all, and it was busy in most rounds. | 47 |
| The game fits itself to the PC | every game | missing | It jerks, and nothing can be turned down. | 47 |
| Simpler far away | many | missing | Expected: Big battles get slow when many people are far away: they still move in full. Models of the shelf are simpler there now. | 90 |

### 22. Handing it over

| System | For | Today | What the player notices today | Step |
| --- | --- | --- | --- | --- |
| Starts on any Windows PC | every game | built, not live | Nothing any more on this PC: the program asks only for files of Windows 10. On a PC of somebody else it was not tried yet. | 36 |
| Icon of the game | every game | built, not live | Nothing any more. A game without a sign of its own gets a star, and nobody is asked about it. | 36 |
| Name and version | every game | built, not live | Nothing any more. A maker is only named when the owner gave a name. | 36 |
| The file one passes on | every game | built, not live | Nothing any more. A new game may go to friends (step 48). | 36 |
| Bought models closed inside the game | every game | built, not live | Nothing in a new game any more. A game from before is closed when its host files are written anew; until then its file is for the owner alone, and the report says so. | 48 |
| Credits | every game | built, not live | Nothing in a new game any more. The game that was finished before has neither file nor page. | 38 |
| Rights of everything on the shelf | every game | on the shelf, not connected | Nothing. The owner notices when they want to sell. | 54 |
| New versions and old saves | every game | built, not live | Nothing in a new game any more: a renamed game finds its folder, a new field gets its usual value, and a state that is too old is put aside with one honest sentence. A game from before finds its things under a new name only after it was built once more under the old one. | 49 |
| What computer it needs | every game | missing | On a laptop it crawls, and nobody said so. | 47 |
| Installer | every game | missing | For strangers a zip looks home-made. | later |
| Signature against the Windows warning | every game | missing | A blue warning before the first start, announced in HOW TO PLAY. | later |
| Ready for a shop page | every game | missing | Nothing in the game. | later |
| Linux version | every game | on the shelf, not connected | Nothing on Windows. | later |
| Browser, phone, Mac, console | every game | missing | One cannot send a link. | later |

## 4. The gates: what is settled before the yes

The talk stays a talk. DEX decides what it can decide, says what matters in half a sentence, and asks only what changes the game:
at most four questions for every game, one or two for its kind, then the yes.

### Asked in every game

| Question | When they do not mind | Checked before the button works | Today |
| --- | --- | --- | --- |
| What do you do most of the time? | None: this is the game | At least three steps that repeat | asked |
| What goes wrong, or what surprises you? | Details by DEX | Somebody or something reacts to the player | asked |
| Where does it happen, and what is different there? | As many places as the kind usually has | Every place has a goal of its own, not only one of them | asked |
| Realistic, mixed or simple shapes? | Low poly when the realistic models cannot fill the game | Only looks are offered that the library can fill for this cast | asked |
| How old is the child? (only when a child is mentioned) | Everybody, without blood | Written down, and nothing in the cast or the effects speaks against it | no place in the template |
| Is this your game? | None: only they can say it | Nothing is open, no contradiction, no forgotten wish, and the last read-through has succeeded | asked, and held back as long as something is open |

"Where does it happen" is not asked for games at a table.

**Nothing is promised that is not there yet.** Many questions and sentences below belong to a system that is still missing, such as the view through
the eyes or three strengths. As long as it is missing DEX neither asks nor says it. It takes the nearest thing quietly,
and only when they asked for it themselves the line goes to "what got smaller".

### Asked only when it matters

| Question | When | Default |
| --- | --- | --- |
| I have no model for the main thing yet. The nearest I have, or something else in its place? | only when the hero or the heart of the game has no model | The nearest thing, named openly; small things are decided by DEX and told |
| It is more than one go can hold. Shall I build a complete first chapter now? | only when it does not fit | A complete smaller game, never a half-finished big one |
| Will you sell it? | only when they speak of selling | Not asked by itself, only when they speak of selling; then things with a personal licence stay out |

### Said in half a sentence, not asked

| What | Default |
| --- | --- |
| What is it called? | DEX proposes one |
| Can they go on where they stopped? | Yes, Continue is the first button as soon as there is something to go on with |
| How do they win, and can they lose? | DEX proposes both; a peaceful game cannot be lost |
| What music fits? (only when there is none for this game) | What the shelf has for this kind; otherwise none, said honestly before the build. They can give their own |
| Alone or with others? (only when they wish for more players) | Alone or against the computer. When they wish for more: say in one sentence what is possible now and offer the nearest thing |
| How many levels, and what is the last one? | Three battles, tracks or places; thirty puzzles; five to seven chapters; one farm year |
| Which language? (only when the chat is not in English) | The language of the chat; mentioned only when it is not English |
| What comes after the last level? | An ending of its own, then one may play on |
| Another device? (only when they mention another device) | Windows only; said once when they mention one |
| On a phone or in the browser? (only when they mention another device) | Windows PC only, said in half a sentence |

46 more are settled quietly, such as the keys, the size of the text, blood (none) and the pause when one looks away. They stand in the data under `ask`.

### For each kind

Battle and strategy are judged by the one finished game, the others by reading the code. "Cannot do without" names the steps that make it this
kind of game, on top of 36 to 48, which every game needs. Others, such as fuller places or a controller, make it nicer and are not named there. What fits none of them, such as sport, a quiz or a music game, takes the nearest kind, and the talk says what is different.

| Kind | Today | Levels | Can one lose | What is kept | Asked as well | Cannot do without |
| --- | --- | --- | --- | --- | --- | --- |
| Action and battle | good: Three places with a round each. The closest to the finished game. | 3 battles | yes | progress | Through their own eyes, or from behind? | 54, 55, 56, 57, 74, 75 |
| Strategy | good: Three battles in which one commands. A base only when they want one, and small until placing buildings is on the shelf. | 3 battles | yes | progress | Do they build a base, or only command? | 49, 54, 55, 57, 74, 75, 76, 81 |
| Role play and adventure | smaller: A complete first chapter in up to three places, not a story of many hours. | 3 places | yes, one starts again near by | everything | How does it end? | 49, 52, 53, 54, 55, 56, 57, 62, 72, 74, 75, 76, 77, 86, 87 |
| Survival and horror | smaller: Outdoors, or in one open hall. Rooms come later. | 3 places | yes | everything | Is there a goal, or does it go on for ever? Through their own eyes, or from behind? | 49, 52, 53, 54, 55, 56, 57, 62, 74, 75, 76, 81, 86 |
| Jump and run | not yet: Without jumping there is no such game. Said before the yes until jumping is on the shelf. | 3 places, several levels each | yes, back to the last safe spot | progress | nothing | 52, 54, 55, 56, 85, 88 |
| Racing | smaller: Up to three flat tracks without bridges or hills. | 3 tracks | yes, by coming too late | progress | Playful or true to life? | 52, 54, 55, 57, 79, 80 |
| Board game | smaller: A known game with its usual rules, written anew each time. The rules of an invented one are read back first. | 1 table | yes | best results | A game one knows, or rules of their own? | 52, 54, 67, 68, 69 |
| Card game | not yet: No deck, no hand of cards and no opponent are on the shelf yet. | 1 table | yes | best results and own cards | Which card game, or one of their own? | 52, 54, 67, 68, 69, 70, 71 |
| Casino | not yet: The hall and its tables are owned, the games on them are not there yet. Play money only. | 1 hall with 2 or 3 games | no, new chips are free | chips | Is there a goal, or does it go on for ever? Which card game, or one of their own? | 54, 67, 68, 70, 71, 83 |
| Puzzle | smaller: Thirty small levels fit. That each one has a solution is not proven yet. | 30 levels | no | progress | nothing | 54, 67, 78 |
| Story | smaller: A walk or a flight with short texts. Decisions and endings come with the conversations. | 5 to 7 chapters | no | everything | How does it end? | 49, 50, 54, 55, 56, 57, 72, 73 |
| Farm | smaller: One field, a few crops, a market. | 1 farm, one year | no | everything | nothing | 49, 54, 55, 56, 57, 62, 76, 82 |
| Building and managing | smaller: Few buildings, written anew each time. | 1 to 3 places | no, or by a goal missed | everything | Is there a goal, or does it go on for ever? | 49, 54, 55, 57, 76, 81 |
| Online world | not yet: Built for one player, full of other adventurers played by the computer. Never promised as online. | 3 places | yes | everything | Shall I build that world for one player, full of other adventurers played by the computer? | 49, 52, 53, 54, 55, 56, 57, 62, 72, 74, 75, 76, 77, 86, 87 |

### How DEX checks what it can keep

As soon as it is clear who and what is in the game, still during the talk (steps 39, 40 and 45):

1. **What does this game need?** The systems for every game, those of its kind, and everything they are built on.
2. **What is there?** Three quiet looks: the systems in this list and on the [shelf](SYSTEMS_SHELF.md), the models, the sounds.
3. **Three piles.**
   *There:* it is used, nobody has to hear of it.
   *Can be made:* it goes into the plan as a job, and when the test is good it goes onto the shelf for the next game.
   *Not possible:* DEX says so with the nearest thing it can do, and the line goes into the part "what got smaller" of the page.
4. **Does it fit?** Maps, new systems and missing models are weighed against what one build can hold. Too big means: a complete first chapter.
5. **The yes.** The button waits while a contradiction, a forgotten wish or a read-through that failed is open.

Built on 2026-12-24, not live yet (steps 39 and 40). How it works:

- **What DEX can put right it puts right** without a word: a key that is no key, a menu for three maps when there is one, a line in "not in this
  version" about something that is there, Unity and Unreal, a menu for many players. What gets smaller by that is told (`talk_gate.repair`).
- **The AI gets one more look** at a wish the last reading could not find and at things that fight with each other.
- **Then one question with a proposal and two ready answers**, one at a time: the last reading failed, a game about jumping, a hero without a model,
  too much for one build, a forgotten wish, two things that do not fit together. DEX understands the answer without an AI, so there is a way on
  also when the plan is used up. Anything else they write goes to the AI together with the question.
- **A reading that fails** is tried once more by itself. When that fails too DEX says so and asks; it never counts as passed.
- **"You decide" counts only as a whole answer.** "Make it scary" and "do it with tanks" are wishes. "Yes, we had that already" is a yes, in English
  and German (`short_answers.py`), and an answer in their own words to DEX's question settles it too: nothing is asked again and again.
- **Too big is asked early,** from the third answer on, and not first at the end. DEX's own ideas wait before a wish of theirs does, and what they said
  by themselves is named last. The AI is told not to ask for that by itself, and never to call something impossible that is not on the list.
- **Nothing is cut in the middle of a sentence.** Long rules keep up to 4,000 letters, and the paper for the coder up to 32,000. What does not fit ends
  after a whole sentence.
- **A wish nobody can fill** is answered in the very next reply and stands in what got smaller. When the AI forgets it, DEX says it itself. The
  template knows one player only, whatever the AI writes.
- **The look for models and sounds** runs beside the talk in a program of its own, with low priority, one at a time. The end of the talk waits
  for it openly, at most 90 seconds; what comes later is told on the page before the yes. A failed look is tried again, three times at most. There are never
  more than two questions about a hero without a model.
- **The language.** What DEX says by itself comes in German when they write German (`own_words.py`: whole sentences, no translation by an AI, and what is stored
  stays English). In any other language DEX puts no English sentence into a reply; what gets smaller stands in the list before the yes, in English. The first
  greeting, the frame of the page and the messages of the build are English for everybody.
- **The end of the talk is short:** at most five lines about what got smaller, the rest stands on the page under "Different from what you asked".
- **How long an answer takes** is what the AI writes. The talk asks Claude for medium effort (`studio_director.TALK_EFFORT`): 65 instead of 126 seconds for the
  same moment, measured once on 2026-12-24. Only the last reading takes its time. A setting of the owner for the planner goes first.

Built on 2026-12-24, not live yet (step 45): **the recipe of each kind.** The table above is the one list. The talk, the check before the yes, the
plan, the screen and the judge read it (`game_kinds.py`), and none of them guesses for itself any more.

- **The template says which kind it is** (`kind.id`), the AI from the first reply on, or else DEX by the words of the owner. A mixture has a main
  kind that leads the talk and a second one whose wishes stay (`kind.also`). A quiz, sport and music take the nearest kind, and the talk says so.
- **Rules, levels or chapters, story, ending, prices and difficulty** have a place in the template, only where the kind needs them. The page shows them as
  one more plain entry. Puzzles and chapters are data and count as no maps. A template from before has no kind. DEX
  takes it for one only when its own words say so clearly, and never for a table game when one sneaks, drives or shoots in it.
- **Four subjects at most, one or two of them only for this kind.** At a table one less, because nobody asks for places there. A game that cannot
  be lost is not asked how one loses.
- **"I decided this, and a word from you changes it: ..."** Two sentences, said once with the third answer, or at the end when the talk was shorter.
  They also stand under Decisions.
- **What a kind cannot be today** is said with the first reply (cards, casino, online world). A jump and run is asked about at once: running and dodging in the
  same places, or another game. Whoever asks for a platform game without jumping is not asked.
- **At a table the first question is about the game,** and the look comes after it, with two answers that have no sky and no water in them (`look_choice.AT_A_TABLE`).
  A realistic look never changes what the game is about: chess keeps its king.
- **What is missing is named for this kind:** "The rules of Chess do not say when it is over and who has won.", "It is not decided yet how the story
  ends.", "Nothing says yet that it is for play money only."
- **The build** gets the kind and its parts and each part belongs to one job; a table gets no health, no small map and no bag on its screen; the
  judge does not call a missing map or enemy a fault at a card game.

Built on 2026-12-25, not live yet (steps 67 to 71): **a game at a table when the finished table lies on the shelf.** The package `table`
([SYSTEMS_SHELF.md](SYSTEMS_SHELF.md)) brings the table, the people, the hands of cards, legal moves, the opponents, taking back and the end of a round. Without it
on the shelf every game is talked about, planned and written as before.

- **What a kind is with it stands beside the kind,** under `"with": {"table": ...}` in the list: what DEX says of it, its one or two questions, what it decides alone.
  A system the package brings names it (`"package": "table"`). `table_game.py` decides which game it suits: board, cards, casino, and a puzzle that is one with cards or
  tiles. A shooter does not learn to take turns because a card game can. Hall machines alone get no table, and falling blocks lie on none.
- **The talk stays a talk about their game,** one thing in each reply and never a list: which game it is, the one rule their family plays otherwise, who sits
  there and how each one plays, what makes a round tense, where the table stands. DEX says how long a round takes ("about 20 minutes" for chess, 10 when nobody knows),
  and "win" ends with that number, so that the quick rounds can compare it.
- **More games are known by their names:** Go Fish, games like Uno, crazy eights, old maid, trick taking, patience, memory; Yahtzee and Kniffel, mahjong and Rummikub,
  Othello, Mühle, ludo's relatives; baccarat, video poker and the one-armed bandit. "Go fish in the lake" and "a string quartet" are none.
- **Real money never.** It is one of the wishes that are answered at once, and nothing on any shelf lifts it. The odds are the true ones, new chips are free.
- **The plan has two parts, three at most:** the game with its rules and its own tests, then how it feels. Six parts are sent back. DEX's own plan is the same two.
- **The screen** has the plates the table fills by itself (whose turn it is, points, last moves, buttons), a page "Opponents" with the three strengths, and the pages with the rules.
  The writer reads one line about them instead of a call for each.

**What a game proves about itself** (step 67), after the last part and after each round of repairs, without a window and with a time limit:

- `game_tests.py` runs the tests the game brings along, not those of the host. A failure goes to the writer once with the question whether the game or the test is wrong, and stays
  open until it passes or is explained. A test that vanishes or is emptied is noticed.
- `table_proof.py` has a finished table play a thousand quick rounds (`DEX_TABLE_PROOF`). A round without an end, one four times longer than was agreed, and a strong opponent
  who wins no more often become work for the writer.
- `dead_buttons.py` presses each button of a menu that only the code answers. When no page came, no round, no setting and no other picture, it is named, whatever the game says about itself.
- The numbers stand in the record of the build. The owner reads one plain sentence, and only when something was wrong and is right now.

## 5. The bundles

The table stands in the order of work.

| Step | Bundle | What the player gets | Size | After | Waits for |
| --- | --- | --- | --- | --- | --- |
| 36 | Starts on every PC, with its own face | The game starts on any Windows PC, fills the screen and has its own small picture, its name and a version. | 2 days | - | - |
| 37 | One way through every game | Start, pause, resume, again and back work the same in every game, and it asks before something is lost. | 2 days | - | the more truthful tester and the better screen kit (branches tester-truth and screen-host) |
| 38 | Settings that work and stay | One full settings page in every game, and every choice is still there tomorrow. The credits are always there. | 2 days | 37 | - |
| 39 | The talk keeps its word | The chat offers only what is there, and the yes waits until nothing is open or forgotten. | 2 days | - | - |
| 40 | No promise DEX cannot keep | Before the yes one hears what is missing, what gets smaller and what is not possible, always with a proposal. | 2 days | 39 | - |
| 41 | The first minute looks like a finished game | A picture while it loads, a title page with a living view and its own lettering, and music where there is some. The game waits when one looks away. Already there: that waiting, and a pointer that is caught in play and free on every page. | 2 days | 37 | - |
| 42 | One level after the other | Levels open by winning, and the best results stay. | 2 days | 37 | - |
| 43 | Continue, and a gentle start | Who comes back goes on with one button. Who is new is shown the first steps, and can see them again. | 2 days | 38, 42 | - |
| 44 | Winning that feels like winning | A real moment when one wins or loses, and an ending after the last level. | 2 days | 37, 38, 42 | - |
| 45 | A recipe for each kind of game | DEX knows what each kind of game needs, decides most of it itself and says it in two sentences. | 2 days | 39 | - |
| 46 | The test knows the standards | 'Finished' means proven: won, closed, opened again, settings still there. | 2 days | 37, 38, 39, 42, 43, 44 | the more truthful tester (branch tester-truth) |
| 47 | Runs smoothly on any PC | The game fits its effort to the PC by itself, one can choose, and it says honestly what PC it needs. | 2 days | 38 | a quiet hour on this PC for the measuring |
| 48 | May be given to friends | Bought models no longer lie open in the file, as their licence demands. From here on a game may leave the house. | 2 days | 36 | - |
| 49 | Long games save themselves | A farm, a journey or a story is there again tomorrow, exactly as one left it. | 2 days | 36, 37 | - |
| 50 | Small scenes | The game shows its big moments for a few seconds, and any key skips them. | 2 days | 37 | - |
| 51 | From one map to the next | A picture instead of a standstill, then a short flight over the new place with its name and goal. | 2 days | 41, 42, 50 | - |
| 92 | Numbers one can turn | A wish such as 'the tanks a bit faster' or 'cheaper' changes one line, and nothing is written anew. | 2 days | - | - |
| 52 | Easy, normal, hard, and small goals | Three strengths, eight small goals beside the big one, after a mistake one starts near by, and what one wins gets its moment. | 2 days | 37, 38 | - |
| 93 | Help where one needs it | What one points at explains itself, and who finds the game too hard plays slower or goes on anyway. | 2 days | 37, 38, 42 | - |
| 53 | A place and a name for each player | Three save places, a name one types and a figure one picks. | 2 days | 37, 49 | - |
| 54 | The shelf gets going | Nobody gets stuck any more, and what is good once is in the next game too. | 2 days | - | - |
| 55 | Nobody walks through walls | Houses, trees and vehicles are solid for people, shots and the camera. | 2 days | 54 | - |
| 56 | A figure that walks well | Walking feels right in every game on foot. | 2 days | 55 | - |
| 57 | From above and from behind | Two finished views that never end up inside a wall. | 2 days | 41, 55 | - |
| 58 | Music for more kinds of games | A tune on the title page and in play where today there is silence. | 2 days | - | a decision of the owner about the music packs he has, or his leave to download free pieces |
| 59 | Places one likes to look at | A readable picture in the dark, finer rain, people with something to do, a soft edge. | 2 days | - | the realistic battlefield (branch battlefield), which works on the same ground |
| 60 | Places without bare or repeated patches | No airfield of bare sand and no rock that stands there 81 times. | 2 days | 54 | - |
| 61 | A word when something breaks | No game vanishes without a word: a sentence at once, or at the next start when it could not speak, and a log of the last three times. | 1 day | 36 | - |
| 62 | Pick up and use | Things light up, show their key and are picked up with a real movement. | 2 days | 56 | - |
| 63 | Keys one can change | Every action can have another key. | 2 days | 38 | - |
| 64 | Playing with a controller | Plug it in and play, with the right signs on the screen. | 2 days | 41, 63 | - |
| 65 | Larger text and other colours | Everybody can read it and tell friend from enemy. | 2 days | 38 | - |
| 66 | One language, and sounds as words | No English buttons in a German game; who hears badly misses nothing. | 2 days | 38 | - |
| 67 | Turns and proven rules | Board, card and puzzle games know what is allowed, can take a move back and explain themselves. | 2 days | 45, 54 | - |
| 68 | A table to play on | A warm room with a table instead of a meadow. | 2 days | - | - |
| 69 | Board games with an opponent | Chess or draughts against three strengths, or two people at one PC. | 2 days | 52, 67, 68 | - |
| 70 | Cards and dice | An honest deck that is dealt and counted right, and dice that roll. | 1 day | 40, 67, 68 | - |
| 71 | A hand of cards | One's own cards fanned out on the screen, played by click or drag. | 2 days | 68, 70 | - |
| 72 | Conversations and stories | People who remember, decisions that count, several endings. | 2 days | 44, 49, 54 | - |
| 73 | Flying, also as a butterfly | A drone hovers, a plane glides, a butterfly flutters. | 2 days | 55 | - |
| 74 | Fighting | Fair fights from the first game on: health, weapons, abilities. | 2 days | - | - |
| 94 | Things that burst and break | Barrels burst, fences splinter, and something is left lying there. | 1 day | 55 | - |
| 75 | Clever opponents and companions | Guards who think, troops who obey, a dog who never gets lost. | 2 days | 37, 54, 74 | - |
| 95 | Sneaking past guards | One can hide, and sees how close one is to being noticed. | 1 day | 56, 75 | - |
| 76 | Bag, money and shops | One finds, carries, buys and sells, and the prices suit each other. | 2 days | 49, 54 | - |
| 77 | Quests, equipment and growing | Tasks one can follow and a hero who gets stronger. | 2 days | 49, 72, 74, 76 | - |
| 78 | Puzzles | Thirty levels, each one proven to have a solution. | 2 days | 42, 67 | - |
| 79 | Driving | Cars that feel like cars. | 2 days | 55 | - |
| 80 | Racing | Laps, places and rivals. | 2 days | 42, 52, 54, 79 | - |
| 81 | Building and making | One places and improves buildings, workers bring what is needed, and one makes things. | 2 days | 37, 49, 54, 76 | - |
| 82 | Farm | Days and seasons, plants that grow, animals that need care. | 2 days | 49, 76 | - |
| 96 | People who remember and have a day | They greet one for what one did, keep friendships, open the shop in the morning and go home at night. | 2 days | 49, 54, 72, 75, 82 | - |
| 83 | Casino | Tables and slot machines with play money and honest odds. | 2 days | 67, 68, 70, 71 | - |
| 84 | Examples for games that are no battles | Card games, stories and races come out as well as battles do. | 2 days | 45 | - |
| 85 | Through the eyes and from the side | Two more finished views. | 2 days | 41, 56 | - |
| 86 | Rooms on one floor | One can go inside: dungeon, detective's house, haunted hall. | 2 days | 55, 57 | - |
| 87 | Doors, gates and switches | Locked treasure rooms, gates that open, levers. | 1 day | 55, 62, 86 | - |
| 88 | Jumping | Jump-and-run games become possible. | 2 days | 52, 56 | - |
| 89 | Tools for the owner | Look at every map at once, take a picture with one key, hand a fault to the chat with another. | 2 days | 36, 61 | - |
| 90 | Big battles stay smooth | Far things cost less, so armies and forests do not make it jerk. | 2 days | - | - |
| 91 | Things that fall and roll | Real balls, dice and towers of blocks. | 2 days | 55 | - |

## 6. Deliberately not done now

| What | Why |
| --- | --- |
| Spoken voices | There is no free voice maker on the shelf whose licence is clear, and text does the job. |
| Getting in, getting out, riding | It stands on two pieces that do not exist yet (using things, driving). After them it is small. |
| Hills, stairs, bridges, upper floors | Weeks of work through every part of the host. Cut it into steps after the walking piece stands. |
| Big worlds that load while you walk | Weeks of work, and the maps of today are filled well only up to about 200 metres. |
| Unseen parts of the map stay dark | Only strategy games gain, and orders and opponents come first. |
| A story told in pictures | First the conversations and endings; then it is one more page kind. |
| Free talk with people in the game | Over the internet every sentence would cost the owner money as long as anybody plays, and it needs a server of his own, because the key may not lie in the game. On the player's PC it would make the download far larger and take strength from the picture. A hundred written lines for each person give most of the feeling and cost nothing afterwards. |
| A few friends over the internet | The writing AI may not use the network, and that is right. It needs a meeting point on the internet that costs money every month. |
| An online world with thousands of players | One build cannot deliver a service. The chat offers the same world for one player. |
| Inspector and console for programmers | The owner is no programmer, and the AI reads the facts through the test door. |
| Installer | A zip is enough for friends, and the free tools for it would have to be downloaded, which the owner decides. |
| Signature against the Windows warning | A certificate costs money every year and wants proof of identity. Shops make it needless. |
| Ready for a shop page | First closed files and clear rights. No upload, no account. |
| Linux version | Nobody has asked for it, and tests and films run on Windows. |
| Browser, phone, Mac, console | Realistic games are too heavy for a browser, and phones need another way to play. |

Also not done: no second screen kit, no second shelf, no new form for the owner to fill in, and nothing that works is written again.

## 7. For whoever works on it

- The words of the data are those of the shelf (`dex-system.json`, `system.json`): `id` is its `name`, and `what`, `needs`, `games`,
  `written_for` and `form` mean the same. New are only the fields the shelf lacks; the list with the reasons stands in the data under `fields`.
- **Games that are made already.** When such a game gets other models, `bevy_adapter.generate` writes all host files anew around its old code. So a new
  piece of the host works only for a game that hands the matter over, as with `takeover`, and after each step of the host Example Game
  still has to build and to open its menu.
- `needs` means: finished first. What is good enough as it is today stands under `enough` as well.
- When a bundle is finished: change the state, the gap and the files in `server/game_systems.json`, then run `tests/test_game_systems.py`.
  It prints the lines this page needs. A state changes to "in every game" only when a finished game has shown it.
- The test also checks that every named file exists and holds the named text, that every need exists, that nothing goes in circles,
  that no bundle comes before what it is built on, that the steps of each kind are complete in themselves, that this page and the roadmap say the same as the
  data, that every name of the owner's list has its place, and that the talk stays short.

## 8. The shelf

The first system lies on it: `ways`, finding the way for people and vehicles. A card learns only what prevents a mistake; since then it has `called`,
the name people hear, in English and German.
All of this belongs to step 54.

| A card gets | Why |
| --- | --- |
| `needs`, for packages too | What a package is built on comes along. Today `add()` always writes an empty list; a single file has it already |
| `wants` | Models, sounds and parts of the screen it cannot do without. They are looked for before the yes; today a finished card table could come without cards |
| `lifts` | Which line of "cannot be built" it takes away. With an ocean on the shelf the talk may promise the sea today, and the plan still avoids all water |
| `known_faults` | What the test found at it and nobody has repaired, shown to whoever plans |
| `by` and `link` | Who made it and where, when it is not own work. The credits name only the licence today |

All of them may be left out, and old cards stay good. `look` is there already and begins to count: a realistic package stays out of a simple game.
Two habits instead of fields: the settings of a system are `pub const` at the top of its file, because the card shows those with their values and
the values in `impl Default` not; and its sentence ends with what it does not do ("Not: bridges").

| A card does not get | Why |
| --- | --- |
| Kind of game, group, settings, proof | They stand in this list. A system on the shelf carries the id of its entry here, and two places would soon say two things |
| Several engines, a number beside the name | A system is written for one engine. The same name in the folder of the other engine is the link |
| Steps for installing, folders | DEX copies, links, tries and takes out again by itself |
| Tests or speed that somebody fills in | Words nobody checks are worse than none. One sentence about limits in USE.md, and `add()` runs the tests a package brings once |

**The three rules for whatever goes there or comes from there:**

1. **Used, or out again.** That a system lies in the project says nothing. After every part DEX counts whether the game's own code calls it and, where the system
   counts itself, whether it did something in the running test (`server/shelf_use.py`). If not, the writer is told at once and has one more try; after that it
   leaves the project, and the owner hears nothing of it. This holds for packages and for single files:
   25 entries of this list are planned as such files, 14 as packages.
2. **A known fault does not go there as finished.** What the test found broken in a system's own subject keeps it off the shelf, in the middle grade too
   (`_keep_systems`, `shelf_use.ill`).
3. **A game that has its own is either repaired or changed over, never both.** The planner sees which files do it by hand. See "Repair or exchange" in
   [`SYSTEMS_SHELF.md`](SYSTEMS_SHELF.md).

Still open: talk and plan do not yet both know that a system on the shelf can take a line out of "cannot be built" (`lifts` above).

A new generation of Bevy empties the offer until each system is brought over. That speaks for few systems that are good.

## 9. The owner's list of 167 systems

The owner brought a list of systems from another chat. Each of them has its place here: `tests/data/owners_list.json` says which, and the test keeps it so.

| Group of that list | Systems | Found their place on the second look |
| --- | --- | --- |
| 1. Core game infrastructure | 20 | 3 |
| 2. User interface systems | 18 | 2 |
| 3. Audio systems | 10 | 2 |
| 4. Player systems | 13 | 3 |
| 5. World and environment systems | 16 | 3 |
| 6. Gameplay systems | 26 | 5 |
| 7. AI and NPC infrastructure | 12 | 5 |
| 8. Multiplayer and networking | 13 | - |
| 9. Accessibility and player experience | 12 | 3 |
| 10. Developer and diagnostic systems | 12 | - |
| 11. Presentation and polish systems | 15 | 6 |
| Together | 167 | 32 |

Of the 32 from the second look 13 led to eleven new entries, among them things that break, people who remember, helps and all numbers in one place, and one that is
deliberately not done: free talk. 18 were a sentence in an entry that was there, such as fishing with the water and the maker's name with the loading page.
One is an inner detail and no system: using objects again instead of making new ones, which the host does where it counts; the measuring of speed would show it.
The other way round, 52 entries here are not on that list, such as turns, cards, a computer opponent, and that the game starts on any PC.
