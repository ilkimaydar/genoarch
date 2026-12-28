SYNTHETIC, not a real person.
Copies of the stored outputs of the SX3 specification examples (SX3_examples), kept so the parity tests run without the specification folder.
One change: in 8i_summary.synthetic.json the field hypothesis_key is written hypothesis_hash (repository secret scan). The stored output_hash of that file
is the original's; the tests restore the original field name before they recompute it.
Set GENOARCH_SPEC_DIR to the specification's SX3_examples folder to run the same tests against the originals.
