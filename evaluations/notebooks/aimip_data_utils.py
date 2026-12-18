import xarray as xr
import numpy as np
import json
import xesmf
import healpy as hp
import fsspec
import os
from copy import deepcopy
import dataclasses
import functools
import scipy.sparse
from matplotlib import pyplot as plt
from typing import Literal

DATA_ROOT = os.environ.get('AIMIP_DATA_ROOT', '../../local_data')
N_REALIZATIONS = 5
GRAVITY = 9.80665 # for geopotential height conversion, standard value
EVALUATION_PRESSURE_LEVELS = [
    100000.,
    85000.,
    70000.,
    50000.,
    25000.,
    10000.,
    5000.,
]
DEFAULT_TIME_LABELS = {
    'all_months': '197810-202412',
    'daily_first_15_months': '19781001-19791231',
    'daily_last_12_months': '20240101-20241231',
}

ACE_FILE_TEMPLATE = 'r{i_r}i1p1f1/{table}/{varname}/{grid}/{label}/{varname}_{table}_ACE2-ERA5_{experiment_name}_r{i_r}i1p1f1_{grid}_{time_period}.nc'
ACE22_FILE_TEMPLATE = 'r{i_r}i1p1f1/{table}/{varname}/{grid}/{label}/{varname}_{table}_ACE2-2-ERA5_{experiment_name}_r{i_r}i1p1f1_{grid}_{time_period}.nc'
ARCHES_WEATHER_AIMIP_FILE_TEMPLATE = 'r{i_r}i1p1f1/{table}/{varname}/{grid}/{varname}_{table}_ArchesWeather_{experiment_name}_r{i_r}i1p1f1_{grid}_{time_period}.nc'
ARCHES_WEATHER_AIMIP_PK_FILE_TEMPLATE = 'r{i_r}i1p1f1/{table}/{varname}/{grid}/{varname}_{table}_ArchesWeather_aimip_r{i_r}i1p1f1_{grid}_{time_period}.nc'
ARCHES_WEATHER_GEN_FILE_TEMPLATE = 'r{i_r}i1p1f1/{table}/{varname}/{grid}/{varname}_{table}_ArchesWeatherGen_{experiment_name}_r{i_r}i1p1f1_{grid}_{time_period}.nc'
DLESYM_FILE_TEMPLATE = 'r{i_r}i1p1f1/{table}/{varname}/{grid}/{label}/{varname}_{table}_DLESyM_{experiment_name}_r{i_r}i1p1f1_{grid}_{time_period}.nc'
NEURAL_GCM_FILE_TEMPLATE = 'r{i_r}i1p1f1/{table}/{varname}/{grid}/{label}/{varname}_{table}_NeuralGCM_{experiment_name}_r{i_r}i1p1f1_{grid}_{time_period}.nc'
NEURAL_GCM_HRD_FILE_TEMPLATE = 'r{i_r}i1p1f1/{table}/{varname}/{grid}/{label}/{varname}_{table}_NeuralGCM-HRD_{experiment_name}_r{i_r}i1p1f1_{grid}_{time_period}.nc'
CBOTTLE_FILE_TEMPLATE = 'r1i1p{i_r}f1/{table}/{varname}/{grid}/{label}/{varname}_{table}_cBottle-1-3_{experiment_name}_r1i1p{i_r}f1_{grid}_{time_period}.nc'
MD_FILE_TEMPLATE = 'r{i_r}i1p1f1/{table}/{varname}/{grid}/{label}/{varname}_{table}_MD-1p5_{experiment_name}_r{i_r}i1p1f1_{grid}_{time_period}.nc'
SONNY_ENS_FILE_TEMPLATE = 'r{i_r}i1p1f1/{table}/{varname}/{grid}/{label}/{varname}_{table}_Sonny-ENS_{experiment_name}_r{i_r}i1p1f1_{grid}_{time_period}.nc'
# DKRZ's ESMValTool files, as published: {label} is the product and table, which differ for pr and dewpoint
ERA5_FILE_TEMLATE = 'mon_1deg_dkrz_v3/native6_ERA5_{label}_{varname}_1978-2024.nc'
GFDL_CM4_AMIP_ZARR_TEMPLATE = 'gs://cmip6/CMIP6/CMIP/NOAA-GFDL/GFDL-CM4/amip/r1i1p1f1/Amon/{varname}/gr1/v20180701'
GFDL_CM4_AMIP_DAILY_ZARR_TEMPLATE = 'gs://cmip6/CMIP6/CMIP/NOAA-GFDL/GFDL-CM4/amip/r1i1p1f1/day/{varname}/gr1/v20180701'
# gs://cmip6 is public: read it anonymously so stale or missing Google credentials can't break the load
CMIP6_GCS_STORAGE_OPTIONS = {'token': 'anon'}

FILE_TEMPLATES = {
    'ACE2.1-ERA5-aimip': ACE_FILE_TEMPLATE,
    'ACE2.1-ERA5-aimip-p2k': ACE_FILE_TEMPLATE,
    'ACE2.1-ERA5-aimip-p4k': ACE_FILE_TEMPLATE,
    'ACE2.2-ERA5-aimip': ACE22_FILE_TEMPLATE,
    'ACE2.2-ERA5-aimip-p2k': ACE22_FILE_TEMPLATE,
    'ACE2.2-ERA5-aimip-p4k': ACE22_FILE_TEMPLATE,
    'ArchesWeather-aimip': ARCHES_WEATHER_AIMIP_FILE_TEMPLATE,
    'ArchesWeather-aimip-p2k': ARCHES_WEATHER_AIMIP_PK_FILE_TEMPLATE,
    'ArchesWeather-aimip-p4k': ARCHES_WEATHER_AIMIP_PK_FILE_TEMPLATE,
    'ArchesWeatherGen-aimip': ARCHES_WEATHER_GEN_FILE_TEMPLATE,
    'ArchesWeatherGen-aimip-p2k': ARCHES_WEATHER_GEN_FILE_TEMPLATE,
    'ArchesWeatherGen-aimip-p4k': ARCHES_WEATHER_GEN_FILE_TEMPLATE,
    'DLESyM-aimip': DLESYM_FILE_TEMPLATE,
    'DLESyM-aimip-p2k': DLESYM_FILE_TEMPLATE,
    'DLESyM-aimip-p4k': DLESYM_FILE_TEMPLATE,
    'NeuralGCM-aimip': NEURAL_GCM_FILE_TEMPLATE,
    'NeuralGCM-aimip-p2k': NEURAL_GCM_FILE_TEMPLATE,
    'NeuralGCM-aimip-p4k': NEURAL_GCM_FILE_TEMPLATE,
    'NeuralGCM-HRD-aimip': NEURAL_GCM_HRD_FILE_TEMPLATE,
    'NeuralGCM-HRD-aimip-p2k': NEURAL_GCM_HRD_FILE_TEMPLATE,
    'NeuralGCM-HRD-aimip-p4k': NEURAL_GCM_HRD_FILE_TEMPLATE,
    'cBottle1.3-aimip': CBOTTLE_FILE_TEMPLATE,
    'cBottle1.3-aimip-p2k': CBOTTLE_FILE_TEMPLATE,
    'cBottle1.3-aimip-p4k': CBOTTLE_FILE_TEMPLATE,
    'MD-1.5 v0.9-aimip': MD_FILE_TEMPLATE,
    'MD-1.5 v0.9-aimip-2k': MD_FILE_TEMPLATE,
    'MD-1.5 v0.9-aimip-4k': MD_FILE_TEMPLATE,
    'Sonny-ENS-aimip': SONNY_ENS_FILE_TEMPLATE,
    'Sonny-ENS-aimip-p2k': SONNY_ENS_FILE_TEMPLATE,
    'Sonny-ENS-aimip-p4k': SONNY_ENS_FILE_TEMPLATE,
    'ERA5': ERA5_FILE_TEMLATE,
}

DEFAULT_GFDL_AM4_CMIP6_VERSION_TAG = 'v20180807'
CATEGORICAL_COLORS = [
    "#E69F00",  # orange         (Okabe-Ito)
    "#332288",  # indigo         (Tol muted), ACE2.2-ERA5: placed second, its position in every figure, so the other models keep their colours
    "#56B4E9",  # sky blue       (Okabe-Ito)
    "#009E73",  # bluish green   (Okabe-Ito)
    "#0072B2",  # blue           (Okabe-Ito)
    "#D55E00",  # vermillion     (Okabe-Ito)
    "#CC79A7",  # reddish purple (Okabe-Ito)
    "#882255",  # wine           (Tol muted)
    "#9900FF",  # violet, Sonny-ENS: placed ninth, its position in every figure, so GFDL-CM4 keeps olive
    "#999933",  # olive          (Tol muted)
]

# Line styles for line plots, in the order of CATEGORICAL_COLORS. Colours that merge under red-green colour vision
# deficiency (orange / vermillion / olive, and bluish green / reddish purple / wine) get different dash patterns.
_DASHED, _DOTTED, _DASHDOT = (0, (4, 1.5)), (0, (1.5, 1)), (0, (4, 1.5, 1.5, 1.5))  # denser than '--', ':' and '-.', which fade at manuscript line widths
CATEGORICAL_LINESTYLES = ['-', '-', '-', '-', '-', _DASHED, _DASHED, _DOTTED, _DASHDOT, _DOTTED]

@dataclasses.dataclass
class EvaluationVariable:
    standard_name: str
    short_name: str
    long_name: str
    units: str 
    standard_pressure_level_indexer: dict[str, list[float]] | None=None
    drop_singleton_pressure_coord: bool=False

    def __post_init__(self):
        if self.standard_pressure_level_indexer is not None and len(self.standard_pressure_level_indexer) > 1:
            raise ValueError("self.standard_pressure_level_indexer can only contain one indexer.")

    def validate_metadata(self, ds: xr.Dataset) -> xr.Dataset:
        assert self.short_name in ds.data_vars, "dataset contains variable"
        if "units" not in ds[self.short_name].attrs:
            print(f"Missing units attribute for {self.standard_name}, providing from defaults.")
            ds[self.short_name].attrs["units"] = self.units
        if "long_name" not in ds[self.short_name].attrs:
            print(f"Missing long_name attribute for {self.standard_name}, providing from defaults.")
            ds[self.short_name].attrs["long_name"] = self.long_name
        return ds

    def to_standard_pressure_levels(self, ds: xr.Dataset, interpolate_to_pressure_levels: bool) -> xr.Dataset:
        """If necessary, select and interpolate to standard evaluation levels."""
        if self.standard_pressure_level_indexer is not None:
            pressure_dim_name = list(self.standard_pressure_level_indexer.keys())[0]
            if pressure_dim_name in ds.coords:
                standard_pressure_levels = np.round(self.standard_pressure_level_indexer[pressure_dim_name], 2)
                ds[pressure_dim_name] = np.round(ds[pressure_dim_name], 2)
                if (
                    min(standard_pressure_levels) < ds[pressure_dim_name].min().item()
                    or 
                    max(standard_pressure_levels) > ds[pressure_dim_name].max().item()
                ):
                    print("Cannot extrapolate to standard pressure levels -- values left missing.")
                if interpolate_to_pressure_levels:
                    ds_out = ds.interp({pressure_dim_name: standard_pressure_levels}, method='linear')
                else:
                    ds_out = (
                        ds
                        .sel({pressure_dim_name: standard_pressure_levels}, method='nearest')
                        .drop_duplicates(pressure_dim_name)
                    )
                if ds_out.sizes[pressure_dim_name] == 1 and self.drop_singleton_pressure_coord:
                    ds_out = ds_out.squeeze().drop_vars(pressure_dim_name)
                return ds_out
            else:
                print(f'Pressure levels specified but no pressure dimension for {self.standard_name}')
        return ds
 
@dataclasses.dataclass
class ExperimentSubmission:
    model_name: str
    submission_dir: str
    experiment_name: str
    label: str | None
    grid: Literal['gr', 'gn']='gn'
    grid_mapping: dict[str, str] | None=None
    renames: dict[str, str] | None=None
    fix_zg: bool=False
    submission_time_labels: dict[str, str] | None=None
    custom_label_mapping: dict[str, str] | None=None
    realization_day_offset: int=0
    data_root: str=DATA_ROOT

    def __post_init__(self):
        if self.experiment_name is None:
            self.experiment_name = ''
        if self.label is None:
            self.label = ''
        if self.renames is None:
            self.renames = {}
        if self.grid_mapping is None:
            self.grid_mapping = {}
        if self.submission_time_labels is None:
            self.submission_time_labels = DEFAULT_TIME_LABELS
        if self.custom_label_mapping is None:
            self.custom_label_mapping = {}

    @property
    def file_template(self) -> str:
        return FILE_TEMPLATES[self.experiment_submission_name]

    @property
    def name(self) -> str:
        return self.model_name

    @property
    def experiment_submission_name(self) -> str:
        if self.experiment_name:
            return f"{self.model_name}-{self.experiment_name}"
        else:
            return self.model_name

    @property
    def reverse_rename(self) -> dict:
        return {v: k for k, v in self.renames.items()}

    def get_grid_for_variable(self, varname: str) -> str:
        if varname in self.grid_mapping:
            return self.grid_mapping[varname]
        else:
            return self.grid

    def get_label(self, table: str, varname: str) -> str:
        if (
            table in self.custom_label_mapping and varname in self.custom_label_mapping[table]
        ):
            return self.custom_label_mapping[table][varname]
        else:
            return self.label
        
    def get_variable_path(
        self,
        variable: EvaluationVariable,
        i_r: int,
        table: str,
        time_period: str,
    ) -> str:
        if variable.short_name in self.renames:
            variable_submission_name = self.renames[variable.short_name]
        else:
            variable_submission_name = variable.short_name
        i_r_day = i_r + self.realization_day_offset
        template = self.submission_time_labels[time_period]
        if isinstance(template, list):
            time_period = template[i_r - 1]
        else:
            time_period = template.format(i_r=i_r, i_r_day=i_r_day)
        file_format = self.file_template.format(
            i_r=i_r,
            table=table,
            varname=variable_submission_name,
            grid=self.get_grid_for_variable(variable.short_name),
            label=self.get_label(table, variable.short_name),
            experiment_name=self.experiment_name,
            time_period=time_period,
        )
        return os.path.join(
            self.data_root,
            self.submission_dir,
            self.experiment_name,
            file_format
        )

    def rename_variable(self, ds: xr.Dataset) -> xr.Dataset:
        """Rename if non CMIP-standard names used."""
        for data_var in ds.data_vars:
            if data_var in self.renames.values():
                ds = ds.rename({data_var: self.reverse_rename[data_var]})
        return ds

    def apply_zg_fix(self, ds: xr.Dataset) -> xr.Dataset:
        """Geopotential height is specified but many submitted geopotential instead. """
        if self.fix_zg and 'zg' in ds.data_vars:
            ds['zg'] /= GRAVITY
        return ds

AIMIP_EXPERIMENT_SUBMISSIONS = [
    ExperimentSubmission(
        model_name='ACE2.1-ERA5',
        submission_dir='Ai2/ACE2-1-ERA5',
        experiment_name='aimip',
        grid='gr',
        grid_mapping={
            'huss': 'gn',
            'pr': 'gn',
            'ps': 'gn',
            'tas': 'gn',
            'ts': 'gn',
            'uas': 'gn',
            'vas': 'gn',   
        },
        label='v20251130'
    ),
    ExperimentSubmission(
        model_name='ACE2.2-ERA5',
        submission_dir='Ai2/ACE2-2-ERA5',
        experiment_name='aimip',
        grid='gr',
        grid_mapping={
            'huss': 'gn',
            'pr': 'gn',
            'ps': 'gn',
            'tas': 'gn',
            'ts': 'gn',
            'uas': 'gn',
            'vas': 'gn',
        },
        label='v20261107'
    ),
    ExperimentSubmission(
        model_name='ArchesWeather',
        submission_dir='ArchesWeather/ArchesWeather-V2',
        experiment_name='aimip',
        label=None,
        renames={'ts': 'tos'},
        fix_zg=True,
        submission_time_labels={
            'all_months': '197810-202501',
            'daily_first_15_months': '19781001-19791231',
            'daily_last_12_months': '20240101-20241231',
        },
    ),
    ExperimentSubmission(
        model_name='ArchesWeatherGen',
        submission_dir='ArchesWeather/ArchesWeatherGen-V2',
        experiment_name='aimip',
        label=None,
        renames={'ts': 'tos'},
        fix_zg=True,
        submission_time_labels={
            'all_months': '197810-202501',
            'daily_first_15_months': '19781001-19791231',
            'daily_last_12_months': '20240101-20241231',
        },
    ),
    ExperimentSubmission(
        model_name='cBottle1.3',
        submission_dir='NVIDIA/CMIP6/AIMIP/NVIDIA/cBottle-1-3',
        experiment_name='aimip',
        label='v20260323',
        fix_zg=True,
    ),
    ExperimentSubmission(
        model_name='DLESyM',
        submission_dir='DLESyM/DLESyM',
        experiment_name='aimip',
        grid='gn',
        label='v20260406',
        realization_day_offset=2,
        submission_time_labels={
            'all_months': [
                '19781016-20241216',  # r1
                '19781016-20241216',  # r2
                '19781016-20241216',  # r3
                '19781016-20241216',  # r4
                '19781016-20250116',  # r5
            ],
            'daily_first_15_months': '1978100{i_r_day}-19841231',
            # the 2024 daily files end on a different day for each member
            'daily_last_12_months': [
                '20240101-20241228',  # r1
                '20240101-20241229',  # r2
                '20240101-20241230',  # r3
                '20240101-20241231',  # r4
                '20240101-20241231',  # r5
            ],
        }
    ),
    ExperimentSubmission(
        model_name='MD-1.5 v0.9',
        submission_dir='UMD-PARETO/MD-1p5',
        experiment_name='aimip',
        grid='gr',
        label='v20251217',
        fix_zg=True,
    ),
    ExperimentSubmission(
        model_name='NeuralGCM',
        submission_dir='Google/NeuralGCM',
        experiment_name='aimip',
        label='v20260304',
        custom_label_mapping={
            'day': {
                'hus': 'v20260306',
                'ps': 'v20260306',
                'ta': 'v20260306',
                'tas': 'v20260306',
                'tdas': 'v20260306',
                'ts': 'v20260306',
                'ua': 'v20260306',
                'uas': 'v20260306',
                'va': 'v20260306',
                'vas': 'v20260306',
                'zg': 'v20260306',
            },
        },
        fix_zg=True,
    ),
    ExperimentSubmission(
        model_name='NeuralGCM-HRD',
        submission_dir='Google/NeuralGCM-HRD',
        experiment_name='aimip',
        label='v20260304',
        custom_label_mapping={
            'day': {
                'hus': 'v20260306',
                'ps': 'v20260305',
                'ta': 'v20260306',
                'tas': 'v20260305',
                'tdas': 'v20260305',
                'ts': 'v20260305',
                'ua': 'v20260306',
                'uas': 'v20260305',
                'va': 'v20260306',
                'vas': 'v20260305',
                'zg': 'v20260306',
            },
        },
        fix_zg=True,
    ),
    ExperimentSubmission(
        model_name='Sonny-ENS',
        submission_dir='KNOU/Sonny-ENS',
        experiment_name='aimip',
        label='v20261209',
    ),
]

ERA5_1DEG = ExperimentSubmission(
    model_name='ERA5',
    submission_dir='ERA5',
    experiment_name=None,
    label='an_v1_Amon',
    renames={'tdas': 'tdps'},  # the CMIP6 name, which the AIMIP protocol called tdas
    custom_label_mapping={'Amon': {'pr': 'fc_v1_Amon', 'tdas': 'an_v1_Emon'}},
)

AIMIP_P2K_EXPERIMENT_SUBMISSIONS = [
    ExperimentSubmission(
        model_name='ACE2.1-ERA5',
        submission_dir='Ai2/ACE2-1-ERA5',
        experiment_name='aimip-p2k',
        grid='gr',
        grid_mapping={
            'huss': 'gn',
            'pr': 'gn',
            'ps': 'gn',
            'tas': 'gn',
            'ts': 'gn',
            'uas': 'gn',
            'vas': 'gn',   
        },
        label='v20251130'
    ),
    ExperimentSubmission(
        model_name='ACE2.2-ERA5',
        submission_dir='Ai2/ACE2-2-ERA5',
        experiment_name='aimip-p2k',
        grid='gr',
        grid_mapping={
            'huss': 'gn',
            'pr': 'gn',
            'ps': 'gn',
            'tas': 'gn',
            'ts': 'gn',
            'uas': 'gn',
            'vas': 'gn',
        },
        label='v20261107'
    ),
    ExperimentSubmission(
        model_name='ArchesWeather',
        submission_dir='ArchesWeather/ArchesWeather-V2',
        experiment_name='aimip-p2k',
        label=None,
        renames={'ts': 'tos'},
        fix_zg=True,
        submission_time_labels={
            'all_months': '197810-202501',
            'daily_first_15_months': '19781001-19791231',
            'daily_last_12_months': '20240101-20241231',
        },
    ),
    ExperimentSubmission(
        model_name='ArchesWeatherGen',
        submission_dir='ArchesWeather/ArchesWeatherGen-V2',
        experiment_name='aimip-p2k',
        label=None,
        renames={'ts': 'tos'},
        fix_zg=True,
        submission_time_labels={
            'all_months': '197810-202501',
            'daily_first_15_months': '19781001-19791231',
            'daily_last_12_months': '20240101-20241231',
        },
    ),
    ExperimentSubmission(
        model_name='cBottle1.3',
        submission_dir='NVIDIA/CMIP6/AIMIP/NVIDIA/cBottle-1-3',
        experiment_name='aimip-p2k',
        label='v20260323',
        fix_zg=True,
    ),
    ExperimentSubmission(
        model_name='DLESyM',
        submission_dir='DLESyM/DLESyM',
        experiment_name='aimip-p2k',
        grid='gn',
        label='v20260406',
        realization_day_offset=2,
        submission_time_labels={
            'all_months': [
                '19781016-20241216',  # r1
                '19781016-20241216',  # r2
                '19781016-20241216',  # r3
                '19781016-20241216',  # r4
                '19781016-20250116',  # r5
            ],
            'daily_first_15_months': '1978100{i_r_day}-19841231',
            # the 2024 daily files end on a different day for each member
            'daily_last_12_months': [
                '20240101-20241228',  # r1
                '20240101-20241229',  # r2
                '20240101-20241230',  # r3
                '20240101-20241231',  # r4
                '20240101-20241231',  # r5
            ],
        }
    ),
    ExperimentSubmission(
        model_name='MD-1.5 v0.9',
        submission_dir='UMD-PARETO/MD-1p5',
        experiment_name='aimip-2k',
        grid='gr',
        label='v20251217',
        fix_zg=True,
    ),
    ExperimentSubmission(
        model_name='NeuralGCM',
        submission_dir='Google/NeuralGCM',
        experiment_name='aimip-p2k',
        label='v20260304',
        fix_zg=True,
    ),
    ExperimentSubmission(
        model_name='NeuralGCM-HRD',
        submission_dir='Google/NeuralGCM-HRD',
        experiment_name='aimip-p2k',
        label='v20260304',
        fix_zg=True,
    ),
    ExperimentSubmission(
        model_name='Sonny-ENS',
        submission_dir='KNOU/Sonny-ENS',
        experiment_name='aimip-p2k',
        label='v20261209',
    ),
]

AIMIP_P4K_EXPERIMENT_SUBMISSIONS = [
    ExperimentSubmission(
        model_name='ACE2.1-ERA5',
        submission_dir='Ai2/ACE2-1-ERA5',
        experiment_name='aimip-p4k',
        grid='gr',
        grid_mapping={
            'huss': 'gn',
            'pr': 'gn',
            'ps': 'gn',
            'tas': 'gn',
            'ts': 'gn',
            'uas': 'gn',
            'vas': 'gn',   
        },
        label='v20251130'
    ),
    ExperimentSubmission(
        model_name='ACE2.2-ERA5',
        submission_dir='Ai2/ACE2-2-ERA5',
        experiment_name='aimip-p4k',
        grid='gr',
        grid_mapping={
            'huss': 'gn',
            'pr': 'gn',
            'ps': 'gn',
            'tas': 'gn',
            'ts': 'gn',
            'uas': 'gn',
            'vas': 'gn',
        },
        label='v20261107'
    ),
    ExperimentSubmission(
        model_name='ArchesWeather',
        submission_dir='ArchesWeather/ArchesWeather-V2',
        experiment_name='aimip-p4k',
        label=None,
        renames={'ts': 'tos'},
        fix_zg=True,
        submission_time_labels={
            'all_months': '197810-202501',
            'daily_first_15_months': '19781001-19791231',
            'daily_last_12_months': '20240101-20241231',
        },
    ),
    ExperimentSubmission(
        model_name='ArchesWeatherGen',
        submission_dir='ArchesWeather/ArchesWeatherGen-V2',
        experiment_name='aimip-p4k',
        label=None,
        renames={'ts': 'tos'},
        fix_zg=True,
        submission_time_labels={
            'all_months': '197810-202501',
            'daily_first_15_months': '19781001-19791231',
            'daily_last_12_months': '20240101-20241231',
        },
    ),
    ExperimentSubmission(
        model_name='cBottle1.3',
        submission_dir='NVIDIA/CMIP6/AIMIP/NVIDIA/cBottle-1-3',
        experiment_name='aimip-p4k',
        label='v20260323',
        fix_zg=True,
    ),
    ExperimentSubmission(
        model_name='DLESyM',
        submission_dir='DLESyM/DLESyM',
        experiment_name='aimip-p4k',
        grid='gn',
        label='v20260406',
        realization_day_offset=2,
        submission_time_labels={
            'all_months': [
                '19781016-20241216',  # r1
                '19781016-20241216',  # r2
                '19781016-20241216',  # r3
                '19781016-20241216',  # r4
                '19781016-20250116',  # r5
            ],
            'daily_first_15_months': '1978100{i_r_day}-19841231',
            # the 2024 daily files end on a different day for each member
            'daily_last_12_months': [
                '20240101-20241228',  # r1
                '20240101-20241229',  # r2
                '20240101-20241230',  # r3
                '20240101-20241231',  # r4
                '20240101-20241231',  # r5
            ],
        }
    ),
    ExperimentSubmission(
        model_name='MD-1.5 v0.9',
        submission_dir='UMD-PARETO/MD-1p5',
        experiment_name='aimip-4k',
        grid='gr',
        label='v20251217',
        fix_zg=True,
    ),
    ExperimentSubmission(
        model_name='NeuralGCM',
        submission_dir='Google/NeuralGCM',
        experiment_name='aimip-p4k',
        label='v20260304',
        fix_zg=True,
    ),
    ExperimentSubmission(
        model_name='NeuralGCM-HRD',
        submission_dir='Google/NeuralGCM-HRD',
        experiment_name='aimip-p4k',
        label='v20260304',
        fix_zg=True,
    ),
    ExperimentSubmission(
        model_name='Sonny-ENS',
        submission_dir='KNOU/Sonny-ENS',
        experiment_name='aimip-p4k',
        label='v20261209',
    ),
]

EVALUATION_VARIABLES = [
    EvaluationVariable(
        standard_name='specific_humidity',
        long_name='specific humidity',
        short_name='hus',
        units='-',
        standard_pressure_level_indexer={'plev': EVALUATION_PRESSURE_LEVELS},
    ),
    EvaluationVariable(
        standard_name='surface_specific_humidity',
        long_name='specific humidity at 2 meters',
        short_name='huss',
        units='-'
    ),
    EvaluationVariable(
        standard_name='dew_point_temperature',
        long_name='dew point temperature at 2 meters',
        short_name='tdas',
        units='K'
    ),
    EvaluationVariable(
        standard_name='precipitation_flux',
        long_name='precipitation_flux at the surface',
        short_name='pr',
        units='kg / s / m **2'
    ),
    EvaluationVariable(
        standard_name='surface_air_pressure',
        long_name='air pressure at the surface',
        short_name='ps',
        units='Pa'
    ),
    EvaluationVariable(
        standard_name='air_pressure_at_sea_level',
        long_name='air pressure at mean sea level',
        short_name='psl',
        units='Pa'
    ),
    EvaluationVariable(
        standard_name='air_temperature',
        long_name='air temperature',
        short_name='ta',
        units='K',
        standard_pressure_level_indexer={'plev': EVALUATION_PRESSURE_LEVELS},
    ),
    EvaluationVariable(
        standard_name='air_temperature',
        long_name='air temperature at 2 meters',
        short_name='tas',
        units='K',
    ),
    EvaluationVariable(
        standard_name='surface_temperature',
        long_name='surface temperature',
        short_name='ts',
        units='K',
    ),
    EvaluationVariable(
        standard_name='eastward_wind',
        long_name='eastward wind',
        short_name='ua',
        units='m s-1',
        standard_pressure_level_indexer={'plev': EVALUATION_PRESSURE_LEVELS},
    ),
    EvaluationVariable(
        standard_name='eastward_wind',
        long_name='eastward wind at 10 meters',
        short_name='uas',
        units='m s-1',
    ),
    EvaluationVariable(
        standard_name='northward_wind',
        long_name='northward wind',
        short_name='va',
        units='m s-1',
        standard_pressure_level_indexer={'plev': EVALUATION_PRESSURE_LEVELS},
    ),
    EvaluationVariable(
        standard_name='northward_wind',
        long_name='northward wind at 10 meters',
        short_name='vas',
        units='m s-1',
    ),
    EvaluationVariable(
        standard_name='geopotential_height',
        long_name='geopotential height',
        short_name='zg',
        units='m',
        standard_pressure_level_indexer={'plev': [5e4]}, # 500 hPa height only
        drop_singleton_pressure_coord=True
    ),
]

def open_variable_from_path(
    path: str,
    evaluation_variable: EvaluationVariable,
    experiment_submission: ExperimentSubmission,
    template: xr.Dataset,
) -> tuple[xr.Dataset, bool]:
    try:
        # keep duration-unit variables numeric: ERA5's scalar forecast_period coordinate otherwise decodes as a
        # timedelta in files rewritten by xarray (tdas) but as a float in the others, and the merge rejects the mix
        variable_dataset = xr.open_dataset(path, chunks={}, decode_timedelta=False)
    except FileNotFoundError:
        print(f"Not found: {path}")
        variable_dataset = xr.full_like(template, fill_value=np.nan)
        missing = True
    else:
        print(path)
        missing = False
        if evaluation_variable.short_name == 'zg':
            pressure_interp = False
        elif evaluation_variable.short_name == 'ta' and experiment_submission.submission_dir == 'DLESyM/DLESyM':
            pressure_interp = False
        else:
            pressure_interp = True
        variable_dataset = (
            variable_dataset
            .pipe(experiment_submission.rename_variable)
            .pipe(experiment_submission.apply_zg_fix)
            .pipe(evaluation_variable.validate_metadata)
            .pipe(evaluation_variable.to_standard_pressure_levels, pressure_interp)
        )
    # singleton height coordinate for surface variables causes xarray merge conflicts
    variable_dataset = variable_dataset.drop_vars("height", errors="ignore") 
    return variable_dataset, missing

def check_time_coverage(name: str, datasets: list[xr.Dataset], time_dim_name: str='time') -> None:
    # the outer merge pads a variable with a shorter record with NaN, which the skipna means and regressions
    # downstream then skip silently (the ERA5 pr file once started in 1979-10), so require equal coverage
    indexes = {var: ds.indexes[time_dim_name] for ds in datasets if time_dim_name in ds.indexes for var in ds.data_vars}
    if not indexes:
        return
    union = functools.reduce(lambda a, b: a.union(b), indexes.values())
    short = {var: union.difference(index) for var, index in indexes.items() if len(index) != len(union)}
    if short:
        details = '; '.join(f'{var} lacks {len(missing)} steps ({missing[0]} to {missing[-1]})' for var, missing in short.items())
        raise ValueError(f'{name}: variables cover different time steps: {details}')

def open_aimip_data(
    experiment_submissions: list[ExperimentSubmission],
    evaluation_variables: list[EvaluationVariable],
    table: Literal['Amon', 'day'],
    time_period: Literal['all_months', 'daily_first_15_months', 'daily_last_12_months']='all_months',
    n_realizations: int=N_REALIZATIONS,
) -> tuple[dict[str, xr.Dataset], dict[list[str]]]:
    experiment_submission_datasets = {}
    missing_files = {}
    for experiment_submission in experiment_submissions:
        submission_missing_files = []
        print(experiment_submission.name)
        evaluation_variable_datasets = []
        for evaluation_variable in evaluation_variables:
            print(evaluation_variable.standard_name)
            realization_datasets = []
            template = xr.Dataset()
            for i_r in range(1, n_realizations + 1):
                variable_path = experiment_submission.get_variable_path(evaluation_variable, i_r, table, time_period)
                realization_dataset, missing = open_variable_from_path(variable_path, evaluation_variable, experiment_submission, template)
                realization_datasets.append(realization_dataset.expand_dims({'realization': [i_r]}))
                if missing:
                    submission_missing_files.append(variable_path)
                else:
                    template = realization_dataset
            evaluation_variable_dataset = xr.concat(realization_datasets, dim='realization', compat='no_conflicts', join='inner')
            evaluation_variable_datasets.append(evaluation_variable_dataset)
        check_time_coverage(experiment_submission.name, evaluation_variable_datasets)
        experiment_submission_dataset = xr.merge(evaluation_variable_datasets, compat='no_conflicts', join='outer')
        experiment_submission_datasets[experiment_submission.name] =  experiment_submission_dataset
        missing_files[experiment_submission.name] = submission_missing_files
    return experiment_submission_datasets, missing_files

def add_latlon_to_dlesym(
    dlesm_ds: xr.Dataset,
    nside: int=64,
    face_dim: str='face', 
    width_dim: str='width', 
    height_dim: str='height', 
    lat_name: str='lat',
    lon_name: str='lon',
    ipix_name: str='i',    
) -> xr.Dataset:
    
    """Add lat and lon variables to the DLESyM HEALPix dataset.
    
    DLESyM dataset is missing lat/lon coords; it has only face/height/width coords.
    With healpy, compute these variables from the sizes of these coords, and add
    them to the dataset as variables (not coords). Also stack the dataset along
    a cell dimension for easier regridding.
    """

    dlesm_ds_out = deepcopy(dlesm_ds) # don't mutate input

    assert dlesm_ds_out.sizes[height_dim] == nside, "height dim size"
    assert dlesm_ds_out.sizes[width_dim] == nside, "width dim size"
    assert dlesm_ds_out.sizes[face_dim] == 12, "face dim size"

    F, Y, X = xr.broadcast(
        dlesm_ds_out[face_dim], dlesm_ds_out[height_dim], dlesm_ds_out[width_dim],
    )
    ipix = hp.xyf2pix(nside, X.values, Y.values, F.values, nest=False)
    lon, lat = hp.pix2ang(nside, ipix, lonlat=True, nest=False)

    # DLESyM lays out each base face with its origin at the face's northern corner (rows running south-west,
    # columns south-east), while healpy's xyf convention puts it at the southern corner: flip both in-face axes
    # (the arrays are also assigned with width and height swapped below)
    lon = lon[:, ::-1, ::-1]
    lat = lat[:, ::-1, ::-1]
    # ring index of each cell under that layout, so that sorting by it gives standard ring order
    ipix = hp.ang2pix(nside, lon, lat, lonlat=True, nest=False)

    # assign as variables
    dlesm_ds_out[lon_name] = xr.DataArray(lon, dims=[face_dim, width_dim, height_dim])
    dlesm_ds_out[lat_name] = xr.DataArray(lat, dims=[face_dim, width_dim, height_dim])
    dlesm_ds_out[ipix_name] = xr.DataArray(ipix, dims=[face_dim, width_dim, height_dim])

    # stack along ipix dim
    dlesm_ds_out = dlesm_ds_out.stack({"cell": [face_dim, width_dim, height_dim]})
    dlesm_ds_out = dlesm_ds_out.sortby(ipix_name)
    dlesm_ds_out = dlesm_ds_out.drop_vars(["cell", face_dim, width_dim, height_dim]).rename({"cell": ipix_name})
    return dlesm_ds_out

def is_healpix(ds: xr.Dataset, cell_dim: str='i') -> bool:
    """True for a HEALPix dataset with one cell dimension holding every pixel (cBottle1.3, DLESyM)."""
    return cell_dim in ds.dims and 'lat' not in ds.dims and bool(hp.isnpixok(ds.sizes[cell_dim]))

@functools.lru_cache(maxsize=8)
def healpix_conservative_weights(nside: int, lat_edges: tuple, lon_edges: tuple, supersampling: int=32):
    """Sparse (n_lat * n_lon, n_pixels) weights for conservative remapping from a ring-ordered HEALPix grid
    to a rectilinear grid with the given cell edges (ascending; lon edges spanning 360 degrees).

    HEALPix pixels are equal-area, so the fraction of a target cell covered by each pixel is estimated by
    counting the pixels of a finer HEALPix grid (nside * supersampling) whose centres fall in the cell,
    grouped by their parent pixel. Pixels centred exactly on a cell edge are split between the cells.
    At nside 64 the default (fine pixels about 0.03 degrees) is converged to 0.005 K RMS equatorward of 60
    degrees for tas, compared with supersampling 64, and 0.02 K RMS (at most 0.45 K) poleward of 80 degrees,
    where 1-degree cells are only a few fine pixels wide. Building takes about 15 s and 6 GB; 64 takes 4x that.
    """
    lat_edges, lon_edges = np.asarray(lat_edges), np.asarray(lon_edges)
    n_lat, n_lon = len(lat_edges) - 1, len(lon_edges) - 1
    nside_fine = nside * supersampling
    fine = np.arange(hp.nside2npix(nside_fine))
    parent = hp.nest2ring(nside, fine // supersampling ** 2)
    lon, lat = hp.pix2ang(nside_fine, fine, nest=True, lonlat=True)
    del fine
    lon = (lon - lon_edges[0]) % 360 + lon_edges[0]
    i_lat = np.searchsorted(lat_edges, lat, side='right') - 1
    i_lon = np.minimum(np.searchsorted(lon_edges, lon, side='right') - 1, n_lon - 1)
    # whole rings (and some columns) of fine pixel centres fall exactly on cell edges, e.g. the equator and
    # 30N on a 1deg grid; split those pixels equally between the neighbouring cells instead of rounding them
    # all to one side
    on_lat = np.isclose(lat, lat_edges[np.clip(i_lat, 0, n_lat)], rtol=0, atol=1e-9)
    on_lon = np.isclose(lon, lon_edges[np.clip(i_lon, 0, n_lon)], rtol=0, atol=1e-9)
    weight = np.where(on_lat, 0.5, 1.0) * np.where(on_lon, 0.5, 1.0)
    rows, cols, vals = [], [], []
    for d_lat, d_lon in [(0, 0), (1, 0), (0, 1), (1, 1)]:
        use = (on_lat if d_lat else True) & (on_lon if d_lon else True)
        j_lat, j_lon = i_lat - d_lat, (i_lon - d_lon) % n_lon
        keep = use & (j_lat >= 0) & (j_lat < n_lat)
        rows.append(j_lat[keep] * n_lon + j_lon[keep])
        cols.append(parent[keep])
        vals.append(weight[keep])
    counts = scipy.sparse.coo_matrix(
        (np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))),
        shape=(n_lat * n_lon, hp.nside2npix(nside)),
    ).tocsr()
    return counts

def regrid_healpix_conservative(src: xr.Dataset, target_grid: xr.Dataset, cell_dim: str='i') -> xr.Dataset:
    """Conservatively remap a ring-ordered HEALPix dataset onto a rectilinear target grid with lat/lon bounds.

    Pixels must be in ring order along cell_dim; where the dataset carries cell coordinates they are checked
    against that order. NaNs are skipped, with the weights renormalized over the valid pixels of each cell.
    """
    npix = src.sizes[cell_dim]
    nside = hp.npix2nside(npix)
    lat_name = next((n for n in ('lat', 'latitude') if n in src.variables), None)
    lon_name = next((n for n in ('lon', 'longitude') if n in src.variables), None)
    if lat_name and lon_name and src[lat_name].dims == (cell_dim,):
        ring = hp.ang2pix(nside, src[lon_name].values, src[lat_name].values, lonlat=True)
        assert np.array_equal(ring, np.arange(npix)), 'HEALPix cells are not in ring order'

    def edges(bnds):
        b = np.sort(bnds.values, axis=-1)
        b = b[np.argsort(b[:, 0])]
        assert np.allclose(b[1:, 0], b[:-1, 1]), 'target cells must be contiguous'
        return tuple(np.append(b[:, 0], b[-1, 1]))
    lat_edges, lon_edges = edges(target_grid['lat_bnds']), edges(target_grid['lon_bnds'])
    assert np.isclose(lon_edges[-1] - lon_edges[0], 360), 'target grid must span all longitudes'
    counts = healpix_conservative_weights(nside, lat_edges, lon_edges)
    lat_out = np.sort(target_grid['lat'].values)
    lon_out = np.sort(target_grid['lon'].values)

    out = xr.Dataset()
    for var, da in src.data_vars.items():
        if cell_dim not in da.dims or var in ('lat', 'lon', 'latitude', 'longitude', cell_dim):
            continue
        other = [d for d in da.dims if d != cell_dim]
        vals = da.transpose(*other, cell_dim).values.reshape(-1, npix)
        valid = np.isfinite(vals)
        num = (counts @ np.where(valid, vals, 0).T).T
        den = (counts @ valid.T.astype(np.float64)).T
        with np.errstate(invalid='ignore', divide='ignore'):
            remapped = np.where(den > 0, num / den, np.nan)
        if np.issubdtype(da.dtype, np.floating):
            remapped = remapped.astype(da.dtype)  # keep the input precision, as xESMF does (and the caches small)
        out[var] = xr.DataArray(
            remapped.reshape(*[da.sizes[d] for d in other], len(lat_out), len(lon_out)),
            dims=other + ['lat', 'lon'],
            coords={**{d: da[d] for d in other if d in da.coords}, 'lat': lat_out, 'lon': lon_out},
        )
    # return in the target grid's own lat/lon order
    out = out.reindex(lat=target_grid['lat'].values, lon=target_grid['lon'].values)
    return transfer_attrs(src, out)

def regrid_dataset(src: xr.Dataset, target_grid: xr.Dataset, sample_dims: list[str] | None=None, **regridder_kwargs) -> xr.Dataset:
    """Regrid dataset to target grid. Sample dimensions are those not part of the grid."""
    if regridder_kwargs.get('method') == 'conservative' and is_healpix(src):
        # ESMF needs cell bounds, which HEALPix doesn't come with; see regrid_healpix_conservative
        return regrid_healpix_conservative(src, target_grid)
    # some grids with points at the poles (ArchesWeather) have bounds extending to +-90.5, which
    # corrupts conservative regridding onto the polar rows of a global target grid
    src, target_grid = [
        ds.assign(lat_bnds=ds['lat_bnds'].clip(-90., 90.)) if 'lat_bnds' in ds else ds
        for ds in (src, target_grid)
    ]
    if sample_dims is not None:
        indexer = {sample_dim: 0 for sample_dim in sample_dims}
        src_no_sample_dims = src.isel(**indexer).squeeze()
    else:
        src_no_sample_dims = src
    regridder = xesmf.Regridder(src_no_sample_dims, target_grid, **regridder_kwargs)
    regridded = regridder.regrid_dataset(src)
    return transfer_attrs(src, regridded)

def transfer_attrs(src: xr.Dataset, dst: xr.Dataset) -> xr.Dataset:
    for var in dst.data_vars:
        if var in src.data_vars:
            dst[var] = dst[var].assign_attrs(src[var].attrs)
    dst = dst.assign_attrs(src.attrs)
    return dst

def compute_huss_from_tdas(tdas: xr.DataArray, ps: xr.DataArray) -> xr.DataArray:
    """Compute huss from tdas.
    
    Compute near-surface specific humidity ('huss') from near-surface dewpoint temperature
    ('tdas') and surface pressure ('ps'). Needed because ERA5 data provides 'tdas', whereas
    CMIP requires 'huss'. See below for formula:
    https://prod.ecmwf-forum-prod.compute.cci2.ecmwf.int/t/how-to-calculate-hus-at-2m-huss/1254

    Args:
        tdas: near-surface dewpoint temperature in K.
        ps: surface pressure in Pa.
        
    Returns:
        Near-surface specific humidity in kg/kg
    """
    Rdry = 287.0597
    Rvap = 461.5250
    a1 = 611.21
    a2 = 273.16
    a3 = 17.502
    a4 = 32.19
    E = a1 * np.exp(a3 * (tdas - a2) / (tdas - a4)) # saturation vapor pressure at dewpoint (Teten's formula)
    huss = (Rdry / Rvap) * E / (ps - ((1 - Rdry / Rvap) * E))
    huss = huss.assign_attrs({'long_name': 'near-surface specific humidity', 'units': '1'})
    return huss

def convert_tdas_to_huss(ds: xr.Dataset) -> xr.Dataset:
    if 'tdas' in ds.data_vars and 'ps' in ds.data_vars and 'huss' not in ds.data_vars:
        print("Converting 'tdas' to 'huss'.")
        ds['huss'] = compute_huss_from_tdas(ds['tdas'], ds['ps'])
        return ds.drop_vars(['tdas'])
    elif 'huss' not in ds.data_vars:
        print("No 'tdas' or 'ps' available to calculate 'huss'.")
    else:
        print("'huss' already present in dataset.")
    return ds

def compute_time_mean(ds: xr.Dataset, start: str, end: str, time_dim_name: str='time') -> xr.Dataset:
    time_subset = ds.sel(**{time_dim_name: slice(start, end)})
    with xr.set_options(keep_attrs=True):
        return time_subset.mean(time_dim_name)

def compute_rms(field: xr.Dataset, lat_dim: str='lat', lon_dim: str='lon') -> xr.Dataset:
    weights = np.cos(np.deg2rad(field[lat_dim]))
    rms = np.sqrt((field ** 2).weighted(weights).mean(dim=[lat_dim, lon_dim]))
    rms = transfer_attrs(field, rms)
    return rms

def compute_weighted_mean(field: xr.Dataset, lat_dim: str='lat', lon_dim: str='lon') -> xr.Dataset:
    weights = np.cos(np.deg2rad(field[lat_dim]))
    mean = field.weighted(weights).mean(dim=[lat_dim, lon_dim])
    mean = transfer_attrs(field, mean)
    return mean

def median_member(metric: xr.DataArray, dim: str = 'realization') -> xr.DataArray:
    """The member whose metric is the median over `dim`, for every other coordinate (e.g. each submission).

    Maps show this one member, ordered by the same global metric the bar charts show, so that a map is an
    actual simulation rather than a blurred average. Members with a NaN metric are skipped; with an even number
    of members the lower of the two middle values is taken. Returns the member labels, to be passed to
    `field.sel({dim: ...})`.
    """
    def _pick(values, labels):
        valid = np.flatnonzero(np.isfinite(values))
        if valid.size == 0:
            return labels[0]  # no metric (e.g. a variable the submission lacks): any member, the field is empty
        ordered = valid[np.argsort(values[valid], kind='stable')]
        return labels[ordered[(valid.size - 1) // 2]]

    labels = metric[dim].values
    return xr.apply_ufunc(
        _pick, metric, kwargs={'labels': labels}, input_core_dims=[[dim]], vectorize=True,
    ).rename(dim)

def compute_error(pred: xr.Dataset, target: xr.Dataset) -> xr.Dataset:
    error = pred - target
    error = transfer_attrs(pred, error)
    return error

def linear_fit(x, y):
    fit = np.polyfit(x, y, 1)
    return fit[0], fit[1]

def compute_decadal_trend(ds: xr.Dataset, start: str, end: str, time_dim_name: str) -> xr.Dataset:
    if time_dim_name == 'year':
        # annual means are indexed by integer year; slicing them with date strings like '1979-01-01'
        # silently drops the first year, so select whole years instead
        start, end = int(str(start)[:4]), int(str(end)[:4])
    ds_subset = ds.sel(**{time_dim_name: slice(start, end)})
    trends, _ = xr.apply_ufunc(
        linear_fit,
        ds_subset.year / 10,
        ds_subset,
        input_core_dims=[['year'], ['year']],
        output_core_dims=[[], []],
        vectorize=True,
        dask='parallelized',
        dask_gufunc_kwargs=dict(allow_rechunk=True),
    )
    return transfer_attrs(ds, trends)

def compute_annual_mean(ds: xr.Dataset, time_dim_name: str='time') -> xr.Dataset:
    # monthly input: average only complete years, rather than silently averaging the months a partial year has
    months_per_year = ds[time_dim_name].groupby(f"{time_dim_name}.year").count()
    incomplete_years = months_per_year['year'].values[months_per_year.values < 12]
    if len(incomplete_years):
        print(f"Dropping incomplete years: {', '.join(str(year) for year in incomplete_years)}")
    annual_mean_ds = ds.groupby(f"{time_dim_name}.year").mean().drop_sel(year=incomplete_years)
    return transfer_attrs(ds, annual_mean_ds)

def compute_global_mean(ds: xr.Dataset, lat_dim: str='lat', lon_dim: str='lon') -> xr.Dataset:
    weights = np.cos(np.deg2rad(ds[lat_dim]))
    global_mean_ds = xr.Dataset()
    global_vars = [var for var in ds.data_vars if all([dim in ds[var].dims for dim in [lat_dim, lon_dim]])]
    for var in global_vars:
        global_mean_ds[var] = ds[var].weighted(weights).mean(dim=[lat_dim, lon_dim])
    return transfer_attrs(ds, global_mean_ds)

def open_variable_from_cmip6_gcs_zarr(
    path: str,
    evaluation_variable: EvaluationVariable,
) -> tuple[xr.Dataset, bool]:
    try:
        variable_dataset = xr.open_zarr(path, storage_options=CMIP6_GCS_STORAGE_OPTIONS)
    except FileNotFoundError:
        print(f"Not found: {path}")
        missing = True
        variable_dataset = xr.Dataset()
    else:
        print(path)
        missing = False
        variable_dataset = evaluation_variable.to_standard_pressure_levels(
            variable_dataset, interpolate_to_pressure_levels=False
        )
    # singleton height coordinate for surface variables causes xarray merge conflicts
    variable_dataset = variable_dataset.drop_vars("height", errors="ignore") 
    return variable_dataset, missing

def load_gfdl_am4_from_cmip6_gcs(
    zarr_template: str,
    eval_variables: list[EvaluationVariable],
    other_variables: list[str],
    version_tag_mapping: dict[str, str] | None=None,
) -> tuple[xr.Dataset, list[str]]:
    root_dir = zarr_template.format(
        varname=eval_variables[0].short_name, version_tag=DEFAULT_GFDL_AM4_CMIP6_VERSION_TAG
    ).split(eval_variables[0].short_name)[0]
    fs, *_ = fsspec.get_fs_token_paths(root_dir, storage_options=CMIP6_GCS_STORAGE_OPTIONS)
    all_variables = [os.path.basename(path) for path in fs.ls(root_dir)]
    eval_variables_shortname = [eval_variable.short_name for eval_variable in eval_variables]
    available_variables = list(set(all_variables).intersection(set(eval_variables_shortname)))
    default_version_tag_mapping = {
        k: DEFAULT_GFDL_AM4_CMIP6_VERSION_TAG for k in available_variables
    }
    if version_tag_mapping is not None:
        version_tag_mapping = {**default_version_tag_mapping, **version_tag_mapping}
    else:
        version_tag_mapping = default_version_tag_mapping
    ds_out = xr.Dataset()
    missing_paths = []
    for eval_variable in [
        eval_variable for eval_variable in eval_variables if eval_variable.short_name in available_variables
    ]:
        varname = eval_variable.short_name
        zarrpath = zarr_template.format(varname=varname, version_tag=version_tag_mapping[varname])
        var_ds, missing = open_variable_from_cmip6_gcs_zarr(zarrpath, eval_variable)
        if missing:
            missing_paths.append(zarrpath)
            continue
        ds_out[varname] = var_ds[varname]
        for other_varname in other_variables:
            if other_varname not in ds_out.data_vars and other_varname in var_ds:
                ds_out[other_varname] = var_ds[other_varname]
    if var_ds.attrs:
        ds_out = ds_out.assign_attrs(var_ds.attrs)
    return ds_out, missing_paths


# --- Cache provenance -------------------------------------------------------
# The reduced caches in cached/ are keyed by filename alone, with the participant
# axis inside each file, so a cache built from one submission version is
# indistinguishable from one built from another: bumping a submission's `label`
# without rebuilding silently re-renders the previous version's numbers. Stamp
# each cache with the submission versions that produced it, and check that stamp
# on restore, so a stale cache fails loudly instead.
#
# GFDL-CM4 is read from the CMIP6 GCS mirror rather than from local_data and
# carries no submission label, so it does not appear in the signature.

CACHE_SIGNATURE_ATTR = 'aimip_submissions'


def submissions_signature(*submission_lists) -> str:
    """Stable JSON description of which submission versions feed a product."""
    signature = {}
    for submissions in submission_lists:
        for submission in submissions:
            entry = {
                'dir': submission.submission_dir,
                'label': submission.label,
            }
            if submission.custom_label_mapping:
                entry['custom_labels'] = submission.custom_label_mapping
            signature[submission.experiment_submission_name] = entry
    return json.dumps(signature, sort_keys=True)


def _signature_diff(cached_signature: str, current_signature: str) -> str:
    cached, current = json.loads(cached_signature), json.loads(current_signature)
    differences = []
    for key in sorted(set(cached) | set(current)):
        if cached.get(key) != current.get(key):
            differences.append(
                f"{key}: cache={cached.get(key)} registry={current.get(key)}"
            )
    return '; '.join(differences)


def write_cache(ds: xr.Dataset, path: str, *submission_lists) -> None:
    """Write a reduced cache, stamped with the submission versions behind it."""
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    stamped = ds.assign_attrs(
        {CACHE_SIGNATURE_ATTR: submissions_signature(*submission_lists)}
    )
    stamped.to_netcdf(path)


def read_cache(path: str, *submission_lists) -> xr.Dataset:
    """Open a reduced cache, refusing one built from other submission versions."""
    ds = xr.open_dataset(path)
    cached_signature = ds.attrs.get(CACHE_SIGNATURE_ATTR)
    current_signature = submissions_signature(*submission_lists)
    if cached_signature is None:
        print(
            f"WARNING: {os.path.basename(path)} carries no {CACHE_SIGNATURE_ATTR} "
            "stamp, so it predates provenance checking and cannot be verified."
        )
    elif cached_signature != current_signature:
        raise ValueError(
            f"{os.path.basename(path)} was built from different submission versions "
            f"than the current registry -- {_signature_diff(cached_signature, current_signature)}. "
            "Rebuild it with RESET_CACHE = True."
        )
    return ds
