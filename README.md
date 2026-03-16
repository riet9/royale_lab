# Riet9 Royale Lab

`Riet9 Royale Lab` is a custom Clash Royale bot workspace focused on live vision, tactical iteration, deck capture, dataset tooling, and fast debugging.

GitHub: [riet9](https://github.com/riet9)

## What Is Inside

- custom desktop control panel
- live emulator capture with visualizer
- heuristic and model policy modes
- dataset logging and labeling tools
- scenario tags and outcome scoring
- current-deck capture from the in-game collection screen

## Main App

```powershell
& "D:\Programms\CR_bot\ClashRoyaleBuildABot-main\.venv\Scripts\python.exe" "D:\Programms\CR_bot\ClashRoyaleBuildABot-main\main.py"
```

Recommended fast gameplay setup:
- disable visualizer
- disable dataset logging
- keep action delay conservative while testing live matches

## Save Current Deck

Open `Decks -> Collection` inside Clash Royale, then use `Save Current Deck` in the app settings.

The app will:
- detect the visible 8-card deck
- store it in `config.yaml`
- reuse it on startup if all cards are supported by existing action classes

If unsupported cards are detected, the app keeps the saved deck in config but falls back to the default supported deck when launching the bot.

## Labeler

```powershell
& "D:\Programms\CR_bot\ClashRoyaleBuildABot-main\.venv\Scripts\python.exe" "D:\Programms\CR_bot\ClashRoyaleBuildABot-main\tools\label_dataset.py"
```

Use it mainly for:
- reviewing `bot_played`
- correcting bad actions
- confirming useful human actions

## Training

Build datasets:

```powershell
& "D:\Programms\CR_bot\ClashRoyaleBuildABot-main\.venv\Scripts\python.exe" "D:\Programms\CR_bot\ClashRoyaleBuildABot-main\training\build_dataset.py" cleaned
& "D:\Programms\CR_bot\ClashRoyaleBuildABot-main\.venv\Scripts\python.exe" "D:\Programms\CR_bot\ClashRoyaleBuildABot-main\training\build_dataset.py" noisy
```

Train a policy:

```powershell
& "D:\Programms\CR_bot\ClashRoyaleBuildABot-main\.venv\Scripts\python.exe" "D:\Programms\CR_bot\ClashRoyaleBuildABot-main\training\train_policy.py" "D:\Programms\CR_bot\ClashRoyaleBuildABot-main\training\artifacts\imitation_dataset_cleaned.csv" cleaned
```

## Notes

- This project is tuned for local experimentation and iterative bot improvement.
- Live gameplay quality depends heavily on capture latency and detector stability.
- For best responsiveness, keep dataset logging off during ordinary bot matches.
