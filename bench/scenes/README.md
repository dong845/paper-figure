# The README figures' scenes

Each folder builds its `docs/readme/gallery-<name>.png`:
`python3 -m paperfig rebuild build bench/scenes/<name>/scene.json --out OUT --facts bench/scenes/<name>/facts.json --analysis bench/scenes/<name>/analysis.draft.json`.
`tests/test_scenes.py` builds all of them with every check. After changing one, export it and replace the README picture.

- `eado`: every MR picture except the edge-target pictures is computed from one slice of the
  [IXI dataset](https://brain-development.org/ixi-dataset/) with a simulated mask and four simulated coils; x^t and its
  residual are those of the first stage. These pictures are CC BY-SA 3.0.
- `udela`, `instantprotect`: pictures are generated stand-ins, or are computed from them (probability maps, exclusion
  field, deformation, face mask) so that all pictures of one subject agree. Outputs are never generated.
- Icons: [Lucide](https://lucide.dev) (ISC). The papers' own figures and text are not stored here.
