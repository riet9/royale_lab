# Contributing

Thanks for your interest in `Riet9 Royale Lab`.

If you want to contribute:
- open an issue or discussion first if the change is large
- keep pull requests focused and easy to review
- include short notes about gameplay impact when changing bot logic
- mention detector, UI, dataset, or policy changes clearly in the description
- avoid mixing major UI changes and gameplay logic changes in one PR when possible

Good contribution areas:
- tactical bot logic
- screen parsing and detection stability
- dataset tooling and label workflows
- training pipeline improvements
- UI and usability improvements

If a change affects gameplay behavior, include:
- what scenario it improves
- what failure it fixes
- any testing notes or known limitations

If a change affects latency or capture reliability, include:
- what part of the pipeline changed
- whether it was tested with `screenrecord` or fallback capture
