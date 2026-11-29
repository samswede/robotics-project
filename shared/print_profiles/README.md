# OrcaSlicer profiles for `rb print`

`rb print` slices headlessly when these three files exist:

    shared/print_profiles/machine.json    printer
    shared/print_profiles/process.json    layer height, walls, infill, supports
    shared/print_profiles/filament.json   material

To get them, set up your printer, process and filament in the OrcaSlicer GUI and save each as a
user preset. Then copy the JSON files from
`~/Library/Application Support/OrcaSlicer/user/default/{machine,process,filament}/` (macOS)
or `~/.config/OrcaSlicer/user/default/...` (Linux), and rename them as above.

They are team-wide on purpose: everyone slices with the same settings, so filament mass and
print time are comparable across projects. If you have several printers, add a folder per
printer and point the `ORCA_PROFILE_DIR` environment variable at it.

The CLI call `rb print` makes (useful for debugging):

    OrcaSlicer --slice 0 --load-settings "machine.json;process.json" --load-filaments filament.json \
               --orient 0 --arrange 1 --outputdir exports/print/<part> exports/3mf/<part>.3mf

OrcaSlicer's CLI flags change between releases. If slicing fails, run `OrcaSlicer --help`
and adjust `print_check` in `tools/rb/layers.py`.
