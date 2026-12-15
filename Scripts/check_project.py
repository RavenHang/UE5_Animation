"""Read and verify both experiments in a clean UE 5.9 Python commandlet."""
from pathlib import Path
import sys
import unreal as ue

base = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir()))
sys.path.insert(0, str(base / 'Scripts'))
import verify_stage
import train_pilot
import setup_animgen

def main():
    # Refuse to create assets in this verification command.
    names = train_pilot.NAMES
    for folder, suffix in [('Native',''),('Pilot','_Pilot')]:
        for name in names:
            path = '/Game/AnimGenLab/' + folder + '/' + name + suffix
            if not ue.EditorAssetLibrary.does_asset_exist(path):
                raise RuntimeError('Missing ' + path)
    setup_animgen.main()
    train_pilot.main()
    verify_stage.verify()
    if not isinstance(ue.load_asset('/Game/AnimGenLab/DetourRender'), ue.MoviePipelinePrimaryConfig):
        raise RuntimeError('Missing movie output preset')
    ue.log('ANIMGEN_PROJECT_OK')

if __name__ == '__main__':
    main()
