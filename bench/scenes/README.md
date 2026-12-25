# The README figures' scenes

Each folder builds its `docs/readme/gallery-<name>.png`:
`python3 -m paperfig rebuild build bench/scenes/<name>/scene.json --out OUT --facts bench/scenes/<name>/facts.json --analysis bench/scenes/<name>/analysis.draft.json`.
`tests/test_scenes.py` builds all of them with every check. After changing one, export it and replace the README picture.

- `eado`: every MR picture except the edge-target pictures is computed from one slice of the
  [IXI dataset](https://brain-development.org/ixi-dataset/) with a simulated mask and four simulated coils; x^t and its
  residual are those of the first stage. These pictures are CC BY-SA 3.0.
- `instantprotect`: the faces are generated stand-ins; the face mask is computed from them. Outputs are never generated.
- `swiftwam`: frames of one LIBERO episode (CC BY 4.0) from
  [lerobot/libero_goal_image](https://huggingface.co/datasets/lerobot/libero_goal_image), episode 0; t+8 and t+32 are cropped.
- `trace-eeg`: a recorded [THINGS-EEG](https://osf.io/anp5v/) response (Gifford et al., 2022, CC BY 4.0), and a CC0
  [photograph](https://commons.wikimedia.org/wiki/File:Young_Cheetah_at_the_Cincinnati_Zoo.png) by HAV0Xunderscore with the
  eight transformed copies computed from it.
- `focusme`: the signal pictures are computed from one synthetic utterance or are schematic maps. `skillweave`: no data pictures.
- Icons: [Lucide](https://lucide.dev) (ISC). The papers' own figures and text are not stored here.
