# Clash Royale Bot Skill Roadmap

This file defines what "playing well" means for our bot and breaks that into
small tactical modules. The goal is to improve the bot in human-like skills,
not just by tweaking one big score function.

## Core Principle

A strong Clash Royale bot should think in layers:

1. Read the board
2. Understand the situation
3. Choose an intent
4. Filter bad actions
5. Pick a good action
6. Evaluate whether the action was useful

That means we should build the bot as a set of tactical skills instead of
trying to learn everything from raw frames alone.

## What "Good Play" Means

A good bot should:

- defend the correct lane
- avoid wasting elixir
- wait when waiting is best
- play tank before support when building a push
- avoid overkilling dying targets with spells
- punish open lanes and avoid bad lanes
- expand pressure after taking a tower
- finish a tower with a spell when lethal is available
- recognize counterpush windows
- avoid switching lanes without a reason

## Skill Modules

### 1. Board Reading

The bot must understand:

- ally and enemy units on each lane
- unit roles: frontline, support, swarm, air, building, wincon
- ally and enemy tower HP
- our hand and ready cards
- match phase

Status:

- mostly implemented
- card roles and tactical context exist
- still missing better per-unit value estimation

### 2. Situation Recognition

The bot should convert raw board state into reusable situations.

Examples:

- `phase_opening`
- `tower_danger_right`
- `support_exposed_left`
- `frontline_window_right`
- `enemy_building_left`
- `open_enemy_right`
- `tower_finish_left`

Status:

- implemented as `scenario_tags`
- not yet used in training dataset

### 3. Opening Discipline

Good opening play means:

- do not dump supports just because elixir exists
- hold for a better frontline setup
- prefer stable starts over random cycle spam

Status:

- partially implemented
- still needs stronger giant/frontline starts

### 4. Defense

Good defense means:

- detect the real danger lane
- react to single dangerous units, not only large pushes
- choose the right type of answer: anchor, tank, support, spell

Status:

- partially implemented
- still inconsistent on some right-lane and single-threat cases

### 5. Frontline Before Support

If we already have support on a lane, the bot should prefer:

- giant
- knight
- minipekka

before adding another support.

Status:

- partially implemented
- still one of the main offensive weaknesses

### 6. Push Building

A push should be built in stages:

1. empty lane -> wincon or frontline
2. support only -> frontline in front
3. frontline only -> add support
4. frontline + support -> spell or continue pressure

Status:

- basic push builder exists
- still needs stronger lane discipline and better sequencing

### 7. Spell Value

Spells should only be used when they have real value:

- clear swarm
- hit air threats
- remove support
- help a push break through
- finish a tower

Bad spell usage includes:

- hitting one dying unit
- overkilling targets that would already die
- casting on the wrong lane

Status:

- significantly improved
- still missing proper anti-overkill and lethal logic

### 8. Open Lane Pressure

After destroying a tower, the bot should:

- push deeper on that lane
- use more forward placements
- stop acting like the old princess tower still exists

Status:

- implemented in lane scoring and push tile bounds
- needs real-world validation and refinement

### 9. Counterpush

The bot should recognize:

- when defense succeeded
- when a support survived
- when a frontline can convert defense into attack

Status:

- partially implemented through `frontline_window`
- still not strong enough as a standalone tactical module

### 10. Tower Finish

The bot should know:

- whether a spell in hand can kill a tower
- when finishing is better than building another push

Status:

- partially recognized in `scenario_tags`
- not yet used in live decision making

### 11. Enemy Resource Approximation

The bot should eventually estimate:

- rough enemy elixir
- rough enemy cycle progress

This does not need to be perfect to be useful.

Status:

- not implemented yet

### 12. Outcome Learning

The bot should record whether a move was useful after a short delay.

This includes:

- damage dealt
- damage prevented
- whether the move died for nothing
- whether a spell was wasted

Status:

- implemented as `bot_outcome_score`
- not yet fully used for prioritizing training or review

## Current Project State

Already implemented:

- tactical context
- role registry
- intent layer
- wait action
- plan persistence
- spell guard
- anti-repeat
- outcome score
- scenario tags
- noisy and cleaned training split

Still weak:

- giant usage
- melee frontline before support
- anti-overkill
- tower finish logic
- right-lane consistency
- counterpush timing

## Recommended Next Order

### Next Block

1. stronger giant/frontline usage
2. hard melee-frontline before support
3. anti-overkill for spells and low-value unit commits

### After That

1. tower finish logic
2. counterpush module
3. enemy elixir approximation
4. scenario tags into dataset/training

### Later

1. intent-aware model
2. outcome-weighted training
3. opponent cycle approximation
4. matchup logic
5. multi-deck support

## Development Rule

For future work, we should prefer:

- one tactical module at a time
- one larger block of changes
- then one meaningful live test

Instead of:

- many tiny score tweaks with constant retesting

This keeps the project understandable and makes progress easier to measure.
