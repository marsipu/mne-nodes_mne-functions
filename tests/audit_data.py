"""Data for executing the mne-functions nodes on the tiny_bids dataset.

The ``DataPool`` computes data on first use from the recordings of the tiny_bids
dataset of mne-nodes and its test derivatives
(``tests/tiny_bids/derivatives/test-data``): the MEG and EEG recording of sub-02
by default, and the EEG of sub-01 and the cHPI, fNIRS and eye-tracking
recordings of the derivatives for the nodes that need them.

``NODE_VALUES`` holds the values of required parameters, which users set, and of
inputs the pool does not provide by their port name, by node. Values only
replace defaults that cannot work with these data, e.g. a high-pass frequency
above the Nyquist frequency. They never rename ports, so that nodes that cannot
work in a pipeline fail. ``RECEIVERS`` chooses the instance of a method's class.
``SKIPPED`` lists nodes that are not executed, e.g. because they download large
datasets; they are left out of the configuration.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from datetime import datetime, timezone
from functools import cached_property
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import mne
import numpy as np
from mne.io.constants import FIFF

BASENAME = "sub-02_ses-meg_task-audvis"
SUBJECT = "fsaverage"
# Values computed again for each use, since the audit closes figures
FRESH = {
    "brain",
    "brain_data",
    "brain_viewer",
    "brain_text",
    "fig",
    "figure_3d",
    "alignment",
    "evoked_field",
    "clickable_image",
}


def find_tiny_bids() -> Path:
    """Return the tiny_bids dataset of an mne-nodes checkout."""
    candidates = []
    if os.environ.get("MNE_NODES_TINY_BIDS"):
        candidates.append(Path(os.environ["MNE_NODES_TINY_BIDS"]))
    import mne_nodes

    candidates.append(Path(mne_nodes.__file__).resolve().parents[2] / "tests")
    candidates.append(Path(__file__).resolve().parents[2] / "mne-nodes" / "tests")
    for candidate in candidates:
        if candidate.name != "tiny_bids":
            candidate = candidate / "tiny_bids"
        if (candidate / "derivatives" / "test-data").is_dir():
            return candidate
    raise FileNotFoundError(
        "tiny_bids with derivatives/test-data of mne-nodes not found; set "
        "MNE_NODES_TINY_BIDS to tests/tiny_bids of an mne-nodes checkout."
    )


class DataPool:
    """Lazily computed data by port name and by class."""

    def __init__(self, tiny_bids: Path, subjects_dir: Path):
        from mne_bids import BIDSPath

        self.bids_path = BIDSPath(
            subject="02", session="meg", task="audvis", datatype="meg", root=tiny_bids
        )
        self.eeg_bids_path = BIDSPath(
            subject="01", session="eeg", task="rest", datatype="eeg", root=tiny_bids
        )
        self.derivatives = tiny_bids / "derivatives" / "test-data"
        # A copy, since nodes may write to it
        self.subjects_dir = subjects_dir
        self.bem_dir = self.subjects_dir / SUBJECT / "bem"
        self._cache: dict[str, Any] = {}
        self.factories: dict[str, Callable[[], Any]] = {
            # Recording
            "raw": lambda: self._read_bids(self.bids_path),
            "raws": lambda: [self.get("raw"), self.get("raw").copy()],
            "raw_er": lambda: self._read_bids(self.bids_path.find_empty_room()),
            "info": lambda: self.get("raw").info,
            "info_from": lambda: self.get("raw").info,
            "ch_names": lambda: self.get("raw").copy().pick("eeg").ch_names[:10],
            "events": lambda: mne.read_events(self._path("eve")),
            "event": lambda: self.get("events")[0],
            "event_id": lambda: self.get("epochs").event_id,
            "annotations": lambda: self.get("raw").annotations,
            "projs": lambda: mne.read_proj(self._path("proj")),
            "projection": lambda: self.get("projs")[0],
            "montage": lambda: self.get("raw").get_montage(),
            "layout": lambda: mne.channels.find_layout(self.get("raw").info, "mag"),
            "pos": lambda: self.get("layout").pos[:, :2],
            "adjacency": lambda: mne.channels.find_ch_adjacency(
                self.get("epochs").info, "mag"
            )[0],
            # Epochs and evoked data
            "epochs": lambda: self._read("epo", mne.read_epochs),
            "epochs_list": lambda: [self.get("epochs"), self.get("epochs").copy()],
            "evokeds": lambda: mne.read_evokeds(self._path("ave")),
            "evoked": lambda: self.get("evokeds")[0],
            "all_evoked": lambda: self.get("evokeds"),
            "all_inst": lambda: self.get("evokeds"),
            "insts": lambda: self.get("evokeds"),
            "times": lambda: self.get("epochs").times,
            "tmin": lambda: 0.0,
            "tstep": lambda: self.get("stc").tstep,
            # Decoding: 8 EEG channels, auditory (0) or visual (1) stimuli
            "epochs_decoding": lambda: (
                self.get("epochs")
                .copy()
                .pick(
                    self.get("epochs").copy().pick("eeg", exclude="bads").ch_names[:8]
                )
            ),
            "X": lambda: self.get("epochs_decoding").get_data(),
            "X_2d": lambda: self.get("X").reshape(len(self.get("X")), -1),
            "data": lambda: self.get("X"),
            "array": lambda: self.get("X"),
            "y": lambda: (self.get("epochs").events[:, 2] > 2).astype(int),
            "epochs_binary": lambda: self._binary_epochs(),
            "csp": lambda: mne.decoding.CSP(n_components=2).fit(
                self.get("X"), self.get("y")
            ),
            "spatial_filter": lambda: mne.decoding.get_spatial_filter_from_estimator(
                self.get("csp"), self.get("epochs_decoding").info
            ),
            "eog_regression": lambda: mne.preprocessing.EOGRegression(
                picks="eeg", picks_artifact="eog"
            ).fit(self.get("epochs")),
            # Data with the average reference projector not applied
            # The stored epochs and evoked data have their projectors applied
            "epochs_noproj": lambda: mne.Epochs(
                self.get("raw"),
                self.get("events"),
                self.get("epochs").event_id,
                self.get("epochs").tmin,
                self.get("epochs").tmax,
                proj=False,
                preload=True,
            ),
            "evoked_noproj": lambda: self.get("epochs_noproj").average(),
            "epochs_tfr_noproj": lambda: self.get("epochs_noproj").compute_tfr(
                "morlet", self.get("freqs"), n_cycles=2
            ),
            "average_tfr_noproj": lambda: self.get("epochs_tfr_noproj").average(),
            "epochs_spectrum_noproj": lambda: self.get("epochs_noproj").compute_psd(
                fmax=40
            ),
            # Single channel types
            "raw_eeg": lambda: self.get("raw").copy().pick("eeg", exclude="bads"),
            "raw_meg": lambda: self.get("raw").copy().pick("meg", exclude=()),
            "epochs_eeg": lambda: self.get("epochs").copy().pick("eeg"),
            "evoked_eeg": lambda: self.get("evoked").copy().pick("eeg"),
            "evoked_mag": lambda: self.get("evoked").copy().pick("mag"),
            # Other recordings
            "raw_bv": lambda: self._read_bids(self.eeg_bids_path),
            "chpi_raw": lambda: mne.io.read_raw_fif(
                self.derivatives / "chpi_raw.fif", allow_maxshield=True, preload=True
            ),
            "chpi_amplitudes": lambda: mne.chpi.compute_chpi_amplitudes(
                self.get("chpi_raw")
            ),
            "chpi_locs": lambda: mne.chpi.compute_chpi_locs(
                self.get("chpi_raw").info, self.get("chpi_amplitudes")
            ),
            "head_pos": lambda: mne.chpi.compute_head_pos(
                self.get("chpi_raw").info, self.get("chpi_locs")
            ),
            "chpi_epochs": lambda: mne.make_fixed_length_epochs(
                self.get("chpi_raw"), 0.5, proj=False, preload=True
            ),
            "ctf_raw": lambda: mne.io.read_raw_fif(
                self.derivatives / "ctf_raw.fif", preload=True
            ),
            "ctf_ica": lambda: mne.preprocessing.ICA(
                n_components=5, allow_ref_meg=True, random_state=0
            ).fit(self.get("ctf_raw"), picks=["mag", "ref_meg"]),
            "evoked_egi": lambda: mne.read_evokeds(self.derivatives / "egi_ave.fif")[0],
            "montage_hpi": lambda: self._montage_hpi(),
            # Without device-to-head transform, as of an empty-room recording
            "raw_erm": lambda: self._raw_erm(),
            "nirs_raw": lambda: mne.io.read_raw_fif(
                self.derivatives / "nirs_raw.fif", preload=True
            ),
            "nirs_od": lambda: mne.preprocessing.nirs.optical_density(
                self.get("nirs_raw")
            ),
            "eyetrack_raw": lambda: mne.io.read_raw_fif(
                self.derivatives / "eyetrack_raw.fif", preload=True
            ),
            "eyetrack_epochs": lambda: mne.make_fixed_length_epochs(
                self.get("eyetrack_raw"), 2.0, preload=True
            ),
            "calibration": lambda: self._calibration(),
            "df": lambda: self.get("epochs").to_data_frame(),
            "factor_levels": lambda: [2],
            "idx": lambda: [0],
            # Covariance and ICA
            "cov": lambda: mne.read_cov(self._path("cov")),
            # The stored covariance is diagonal
            "cov_full": lambda: mne.compute_covariance(self.get("epochs"), tmax=0),
            "noise_cov": lambda: self.get("cov"),
            "data_cov": lambda: mne.compute_covariance(self.get("epochs")),
            "ica": lambda: mne.preprocessing.read_ica(self._path("ica")),
            "icas": lambda: [self.get("ica")],
            # Anatomy and source modeling
            "subject": lambda: SUBJECT,
            "trans": lambda: mne.read_trans(self._path("trans")),
            "mri_head_t": lambda: mne.transforms.invert_transform(self.get("trans")),
            "surfs": lambda: mne.read_bem_surfaces(
                self.bem_dir / "fsaverage-ico3-bem.fif"
            ),
            "surf": lambda: self.get("surfs")[0],
            "bem": lambda: mne.make_bem_solution(self.get("surfs")),
            "src": lambda: mne.read_source_spaces(
                self.bem_dir / "fsaverage-oct3-src.fif"
            ),
            "src_orig": lambda: self.get("src"),
            "src_from": lambda: self.get("src"),
            # With the interpolator to MRI voxels, which the stored one lacks
            "vol_src": lambda: mne.setup_volume_source_space(
                SUBJECT, pos=30.0, bem=self.get("bem"), subjects_dir=self.subjects_dir
            ),
            "mixed_src": lambda: self.get("src") + self.get("vol_src"),
            "src_dist": lambda: mne.add_source_space_distances(self.get("src").copy()),
            "surf_maps": lambda: mne.make_field_map(
                self.get("evoked"), self.get("trans"), SUBJECT, self.subjects_dir
            ),
            "resmat": lambda: mne.minimum_norm.make_inverse_resolution_matrix(
                self.get("fwd"), self.get("inv"), method="MNE", lambda2=1 / 9
            ),
            # With one value per source, of fixed orientation
            "resmat_fixed": lambda: mne.minimum_norm.make_inverse_resolution_matrix(
                self.get("fwd_fixed"),
                mne.minimum_norm.make_inverse_operator(
                    self.get("info"),
                    mne.convert_forward_solution(self.get("fwd"), surf_ori=True),
                    self.get("cov"),
                    fixed=True,
                ),
                method="MNE",
                lambda2=1 / 9,
            ),
            "fwd_fixed": lambda: mne.convert_forward_solution(
                self.get("fwd"), surf_ori=True, force_fixed=True
            ),
            "montage_mri": lambda: self._montage_mri(),
            "montage_mni": lambda: mne.channels.make_dig_montage(
                mne.channels.make_standard_montage("standard_1020").get_positions()[
                    "ch_pos"
                ],
                coord_frame="mni_tal",
            ),
            # Of the white matter of the left hemisphere
            "vol_src_label": lambda: mne.setup_volume_source_space(
                SUBJECT,
                pos=10.0,
                mri=self.get("aparc_aseg"),
                volume_label=[WHITE_MATTER],
                subjects_dir=self.subjects_dir,
            ),
            "scaled_subject": lambda: self._scaled_subject(),
            "layered_mesh": lambda: self.get("brain").layered_meshes["lh"],
            "layered_mesh_overlay": lambda: self._layered_mesh_overlay(),
            # Data of 3 EEG channels to predict a fourth, by sample
            "X_rf": lambda: self.get("raw_eeg").get_data()[:3].T,
            "y_rf": lambda: self.get("raw_eeg").get_data()[3:4].T,
            "clusters": lambda: mne.stats.spatio_temporal_cluster_1samp_test(
                np.random.default_rng(0).normal(
                    1.0, 1.0, (4, 2, len(self.get("stc").data))
                ),
                adjacency=mne.spatial_src_adjacency(self.get("fwd")["src"]),
                n_permutations=8,
                seed=0,
            ),
            "aparc_aseg": lambda: str(
                self.subjects_dir / SUBJECT / "mri" / "aparc+aseg.mgz"
            ),
            "fwd": lambda: mne.read_forward_solution(self._path("fwd")),
            "forward": lambda: self.get("fwd"),
            "fwds": lambda: [self.get("fwd")],
            "vol_fwd": lambda: mne.make_forward_solution(
                self.get("info"),
                self.get("trans"),
                self.get("vol_src"),
                self.get("bem"),
            ),
            "inv": lambda: self._inverse("fwd", 0.2),
            "inverse_operator": lambda: self.get("inv"),
            "vol_inv": lambda: self._inverse("vol_fwd", 1.0),
            "stc": lambda: self._apply_inverse("inv", None),
            "stcs": lambda: [self.get("stc"), self.get("stc").copy()],
            "stc_true": lambda: self.get("stc"),
            "stc_est": lambda: self.get("stc"),
            "stc_from": lambda: self.get("stc"),
            "vertices": lambda: self.get("stc").vertices,
            "stc_vector": lambda: self._apply_inverse("inv", "vector"),
            "stc_vol": lambda: self._apply_inverse("vol_inv", None),
            "stc_vol_vector": lambda: self._apply_inverse("vol_inv", "vector"),
            "stc_mixed": lambda: self._mixed_stc(vector=False),
            "stc_mixed_vector": lambda: self._mixed_stc(vector=True),
            "labels": lambda: mne.read_labels_from_annot(
                SUBJECT, "aparc", subjects_dir=self.subjects_dir
            )[:4],
            # bankssts-lh
            "label": lambda: self.get("labels")[0],
            "label_src": lambda: self.get("label").restrict(self.get("src")),
            "stc_single": lambda: self._single_source_stc(),
            "morph": lambda: mne.compute_source_morph(
                self.get("src"),
                SUBJECT,
                SUBJECT,
                spacing=None,
                subjects_dir=self.subjects_dir,
            ),
            "dipole": lambda: mne.fit_dipole(
                self.get("evoked").copy().crop(0, 0.02),
                self.get("cov"),
                self.get("bem"),
                self.get("trans"),
            )[0],
            "dip": lambda: self.get("dipole"),
            # At the first source, for two times
            "dipole_fixed_position": lambda: mne.Dipole(
                [0.0, 0.01],
                self.get("src")[0]["rr"][self.get("src")[0]["vertno"][[0, 0]]],
                [1e-8, 1e-8],
                [[0.0, 0.0, 1.0]] * 2,
                [100.0, 100.0],
            ),
            "dipoles": lambda: [self.get("dipole")],
            "dipolefixed": lambda: mne.fit_dipole(
                self.get("evoked").copy(),
                self.get("cov"),
                self.get("bem"),
                self.get("trans"),
                pos=self._inner_skull_center(),
                ori=np.array([0.0, 0.0, 1.0]),
            )[0],
            "filters": lambda: mne.beamformer.make_lcmv(
                self.get("epochs").info,
                self.get("fwd"),
                self.get("data_cov"),
                reg=0.05,
                noise_cov=self.get("cov"),
            ),
            "coregistration": lambda: mne.coreg.Coregistration(
                self.get("raw").info, SUBJECT, self.subjects_dir, fiducials="auto"
            ),
            "static": lambda: self._mri("T1"),
            "moving": lambda: self._mri("brain"),
            "base_image": lambda: self._mri("T1"),
            # Time-frequency data
            "freqs": lambda: np.array([20.0, 30.0]),
            "epochs_tfr": lambda: self.get("epochs").compute_tfr(
                "morlet", self.get("freqs"), n_cycles=2
            ),
            "tfr": lambda: self.get("epochs_tfr"),
            "average_tfr": lambda: self.get("epochs_tfr").average(),
            "all_tfr": lambda: [self.get("average_tfr"), self.get("average_tfr")],
            "raw_tfr": lambda: self.get("raw").compute_tfr(
                "morlet", self.get("freqs"), n_cycles=2
            ),
            "epochs_tfr_array": lambda: mne.time_frequency.EpochsTFRArray(
                **self._tfr_kwargs("epochs_tfr")
            ),
            "average_tfr_array": lambda: mne.time_frequency.AverageTFRArray(
                **self._tfr_kwargs("average_tfr"), nave=1
            ),
            "raw_tfr_array": lambda: mne.time_frequency.RawTFRArray(
                **self._tfr_kwargs("raw_tfr")
            ),
            "spectrum": lambda: self.get("raw").compute_psd(fmax=40),
            "all_spectrum": lambda: [self.get("spectrum"), self.get("spectrum")],
            "epochs_spectrum": lambda: self.get("epochs").compute_psd(fmax=40),
            "spectrum_array": lambda: mne.time_frequency.SpectrumArray(
                self.get("spectrum").get_data(exclude=()),
                self.get("spectrum").info,
                self.get("spectrum").freqs,
            ),
            "epochs_spectrum_array": lambda: mne.time_frequency.EpochsSpectrumArray(
                self.get("epochs_spectrum").get_data(exclude=()),
                self.get("epochs_spectrum").info,
                self.get("epochs_spectrum").freqs,
            ),
            "csd": lambda: mne.time_frequency.csd_morlet(
                self.get("epochs"), self.get("freqs"), n_cycles=2
            ),
            # Reports and figures
            "report": lambda: mne.Report(subjects_dir=self.subjects_dir),
            "fig": lambda: self.get("evoked").plot(show=False),
            "image_path": lambda: self._image_path(),
            "figure_3d": lambda: mne.viz.create_3d_figure((300, 300)),
            "alignment": lambda: mne.viz.plot_alignment(
                self.get("info"),
                self.get("trans"),
                SUBJECT,
                self.subjects_dir,
                eeg=True,
                meg=False,
            ),
            "brain": lambda: mne.viz.Brain(
                SUBJECT, hemi="lh", surf="white", subjects_dir=self.subjects_dir
            ),
            "brain_data": lambda: self.get("stc").plot(
                SUBJECT, hemi="lh", subjects_dir=self.subjects_dir, time_viewer=False
            ),
            "brain_viewer": lambda: self.get("stc").plot(
                SUBJECT, hemi="lh", subjects_dir=self.subjects_dir, time_viewer=True
            ),
            "brain_text": lambda: self._brain_text(),
            "evoked_field": lambda: mne.viz.EvokedField(
                self.get("evoked"), self.get("surf_maps")
            ),
            "report_content": lambda: self._report_content(),
            "acq_parser": lambda: mne.AcqParserFIF(self.get("chpi_raw").info),
            "hed_annotations": lambda: mne.HEDAnnotations(
                [0.5], [0.1], ["audit"], ["Sensory-event"]
            ),
            "clickable_image": lambda: self._clickable_image(),
            "source_simulator": lambda: self._source_simulator(),
            "complex_epochs_tfr": lambda: self.get("epochs").compute_tfr(
                "morlet", self.get("freqs"), n_cycles=2, output="complex"
            ),
            # The projectors reduce the rank of the data, not of the noise
            "dics_filters": lambda: mne.beamformer.make_dics(
                self.get("epochs").info,
                self.get("fwd"),
                self.get("csd").mean(),
                noise_csd=self.get("csd").mean(),
                rank="info",
            ),
            "dics_filters_freqs": lambda: mne.beamformer.make_dics(
                self.get("epochs").info,
                self.get("fwd"),
                self.get("csd"),
                noise_csd=self.get("csd"),
                rank="info",
            ),
            # Values of common required parameters
            "sfreq": lambda: 100.0,
            "title": lambda: "Audit",
            "mapping": lambda: {},
            "ref_channels": lambda: "average",
            "picks": lambda: "meg",
            "func": lambda: np.abs,
            "fun": lambda: np.abs,
            "decim": lambda: 2,
            "tshift": lambda: 0.0,
            "l_freq": lambda: 1.0,
            "h_freq": lambda: 30.0,
            "baseline": lambda: (None, 0),
            "epochs_data": lambda: self.get("epochs").get_data(),
            "subject_to": lambda: SUBJECT,
            "subject_from": lambda: SUBJECT,
            "lambda2": lambda: 1 / 9,
            "tmax": lambda: 0.1,
            "base_estimator": lambda: self._estimator(),
            "estimator": lambda: self._estimator(),
            "freq": lambda: 10.0,
            "frequencies": lambda: self.get("freqs"),
        }
        # Instances by class name, e.g. for the receiver of a method
        self.class_keys = {
            "Raw": "raw",
            "Epochs": "epochs",
            "Evoked": "evoked",
            "Info": "info",
            "Annotations": "annotations",
            "DigMontage": "montage",
            "Layout": "layout",
            "Projection": "projection",
            "Covariance": "cov",
            "ICA": "ica",
            "SourceSpaces": "src",
            "Forward": "fwd",
            "SourceEstimate": "stc",
            "VectorSourceEstimate": "stc_vector",
            "VolSourceEstimate": "stc_vol",
            "VolVectorSourceEstimate": "stc_vol_vector",
            "MixedSourceEstimate": "stc_mixed",
            "MixedVectorSourceEstimate": "stc_mixed_vector",
            "Label": "label",
            "SourceMorph": "morph",
            "Dipole": "dipole",
            "DipoleFixed": "dipolefixed",
            "Beamformer": "filters",
            "Coregistration": "coregistration",
            "EpochsTFR": "epochs_tfr",
            "AverageTFR": "average_tfr",
            "RawTFR": "raw_tfr",
            "BaseTFR": "average_tfr",
            "EpochsTFRArray": "epochs_tfr_array",
            "AverageTFRArray": "average_tfr_array",
            "RawTFRArray": "raw_tfr_array",
            "Spectrum": "spectrum",
            "EpochsSpectrum": "epochs_spectrum",
            "SpectrumArray": "spectrum_array",
            "EpochsSpectrumArray": "epochs_spectrum_array",
            "CrossSpectralDensity": "csd",
            "Report": "report",
            "Brain": "brain",
            "Transform": "trans",
            "Calibration": "calibration",
            "HEDAnnotations": "hed_annotations",
            "AcqParserFIF": "acq_parser",
            "EvokedField": "evoked_field",
            "ClickableImage": "clickable_image",
            "SpatialFilter": "spatial_filter",
            "SourceSimulator": "source_simulator",
            "EOGRegression": "eog_regression",
            "LayeredMesh": "layered_mesh",
        }

    def _path(self, kind: str) -> Path:
        return self.derivatives / f"{BASENAME}_{kind}.fif"

    def _read(self, kind: str, reader: Callable, **kwargs: Any) -> Any:
        return reader(self._path(kind), **kwargs)

    @staticmethod
    def _read_bids(bids_path: Any) -> Any:
        from mne_bids import read_raw_bids

        return read_raw_bids(bids_path, verbose=False).load_data()

    def _inverse(self, fwd_key: str, loose: float) -> Any:
        return mne.minimum_norm.make_inverse_operator(
            self.get("info"), self.get(fwd_key), self.get("cov"), loose=loose
        )

    def _apply_inverse(self, inv_key: str, pick_ori: str | None) -> Any:
        return mne.minimum_norm.apply_inverse(
            self.get("evoked"), self.get(inv_key), pick_ori=pick_ori
        )

    def _mixed_stc(self, vector: bool) -> Any:
        surface = self.get("stc_vector" if vector else "stc")
        volume = self.get("stc_vol_vector" if vector else "stc_vol")
        kind = mne.MixedVectorSourceEstimate if vector else mne.MixedSourceEstimate
        return kind(
            np.concatenate([surface.data, volume.data]),
            [*surface.vertices, *volume.vertices],
            surface.tmin,
            surface.tstep,
            SUBJECT,
        )

    def _binary_epochs(self) -> Any:
        """Return epochs of auditory and visual stimuli in equal numbers."""
        epochs = self.get("epochs").copy()
        epochs = mne.epochs.combine_event_ids(
            epochs, ["Auditory/Left", "Auditory/Right"], {"Auditory": 12}
        )
        epochs = mne.epochs.combine_event_ids(
            epochs, ["Visual/Left", "Visual/Right"], {"Visual": 34}
        )
        return epochs.equalize_event_counts()[0]

    def _calibration(self) -> Any:
        values = json.loads(
            (self.derivatives / "eyetrack_calibration.json").read_text("utf-8")
        )
        values = {
            key: np.array(value) if isinstance(value, list) else value
            for key, value in values.items()
        }
        return mne.preprocessing.eyetracking.Calibration(**values)

    def _montage_mri(self) -> Any:
        """Return the EEG montage in MRI coordinates."""
        montage = self.get("raw").get_montage()
        montage.apply_trans(self.get("trans"))
        return montage

    def _single_source_stc(self) -> Any:
        """Return a source estimate of the first source only."""
        stc = self.get("stc")
        return mne.SourceEstimate(
            np.ones((1, len(stc.times))),
            [stc.vertices[0][:1], np.array([], int)],
            stc.tmin,
            stc.tstep,
            SUBJECT,
        )

    def _montage_hpi(self) -> Any:
        """Return the HPI coils in head and device coordinates and fiducials."""
        info = self.get("chpi_raw").info
        dig = [d for d in info["dig"] if d["kind"] <= FIFF.FIFFV_POINT_HPI]
        # The fitted coil positions in device coordinates
        for point in info["hpi_results"][-1]["dig_points"]:
            dig.append({**point, "coord_frame": FIFF.FIFFV_COORD_DEVICE})
        return mne.channels.DigMontage(dig=dig, ch_names=[])

    def _raw_erm(self) -> Any:
        raw = _without_bads(self.get("raw_meg"))
        with raw.info._unlock():
            raw.info["dev_head_t"] = None
        return raw

    def _inner_skull_center(self) -> Any:
        """Return the center of the inner skull in head coordinates."""
        center = self.get("surfs")[0]["rr"].mean(0)
        return mne.transforms.apply_trans(self.get("mri_head_t"), center)

    def _layered_mesh_overlay(self) -> Any:
        """Return the mesh of a hemisphere with an overlay."""
        brain = self.get("brain")
        geometry = brain.geo["lh"]
        mesh = brain.layered_meshes["lh"]
        mesh.add_overlay(
            np.linspace(0.0, 1.0, len(geometry.coords)),
            "viridis",
            [0.0, 1.0],
            0.5,
            "audit",
        )
        return mesh

    def _scaled_subject(self) -> str:
        """Scale fsaverage once for the nodes that scale its files."""
        mne.scale_mri(
            SUBJECT, SCALED, 1.1, overwrite=True, subjects_dir=self.subjects_dir
        )
        # Left for scale_bem and scale_source_space
        for kind in ("bem", "src"):
            for path in (self.subjects_dir / SCALED / "bem").glob(f"*-{kind}.fif"):
                path.unlink()
        return SCALED

    def _image_path(self) -> str:
        path = Path("audit_image.png").resolve()
        figure = self.get("evoked").plot(show=False)
        figure.savefig(path)
        return str(path)

    def _brain_text(self) -> Any:
        brain = self.get("brain")
        brain.add_text(0.1, 0.9, "Audit", name="audit")
        return brain

    def _report_content(self) -> Any:
        report = mne.Report()
        report.add_html("<p>Audit</p>", title="Audit")
        return report

    @staticmethod
    def _clickable_image() -> Any:
        from mne.viz import ClickableImage

        image = ClickableImage(np.eye(10))
        for position in ((1.0, 2.0), (3.0, 4.0), (5.0, 6.0)):
            image.onclick(_click(*position))
        return image

    def _source_simulator(self) -> Any:
        simulator = mne.simulation.SourceSimulator(
            self.get("src"), tstep=0.01, duration=0.1
        )
        simulator.add_data(self.get("label_src"), np.ones(5), np.array([[0, 0, 1]]))
        return simulator

    @staticmethod
    def _estimator() -> Any:
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler

        return make_pipeline(StandardScaler(), LogisticRegression())

    def _tfr_kwargs(self, key: str) -> dict[str, Any]:
        tfr = self.get(key)
        return {
            "info": tfr.info,
            "data": tfr.data,
            "times": tfr.times,
            "freqs": tfr.freqs,
        }

    def _mri(self, name: str) -> Any:
        import nibabel as nib

        return nib.load(self.subjects_dir / SUBJECT / "mri" / f"{name}.mgz")

    @cached_property
    def class_names(self) -> dict[str, str]:
        """Return the pool keys of classes by lower-case class name."""
        return {name.lower(): key for name, key in self.class_keys.items()}

    def __contains__(self, name: str) -> bool:
        return name in self._cache or name in self.factories

    def get(self, name: str) -> Any:
        """Return a value, computing it on first use."""
        if name in FRESH:
            return self.factories[name]()
        if name not in self._cache:
            self._cache[name] = self.factories[name]()
        return self._cache[name]

    def add(self, name: str, value: Any) -> None:
        """Add a value, e.g. a result of another node."""
        self._cache.setdefault(name, value)


def _pool(key: str) -> Callable[[DataPool, Any], Any]:
    """Return a value of the pool."""
    return lambda pool, receiver: pool.get(key)


def _value(value: Any) -> Callable[[DataPool, Any], Any]:
    """Return a value that is callable itself, e.g. a function."""
    return lambda pool, receiver: value


def _renamed_channel(inst: Any) -> Any:
    """Return the first channel of an instance under a new name."""
    channel = inst.copy().pick([inst.ch_names[0]])
    # Spectra and time-frequency data have no rename_channels
    mne.rename_channels(channel.info, {inst.ch_names[0]: "AUDIT 001"})
    return channel


def _click(x: float, y: float) -> SimpleNamespace:
    """Return a matplotlib pick event at a position."""
    return SimpleNamespace(mouseevent=SimpleNamespace(xdata=x, ydata=y))


def _without_bads(inst: Any) -> Any:
    inst = inst.copy()
    inst.info["bads"] = []
    return inst


def _figure(pool: DataPool, receiver: Any) -> Any:
    import matplotlib.pyplot as plt

    return plt.figure()


def _eeg_signal(pool: DataPool, receiver: Any) -> Any:
    return pool.get("raw_eeg").get_data()[:2]


def _stc_values(key: str) -> Callable[[DataPool, Any], dict]:
    def values(pool: DataPool, receiver: Any) -> dict:
        stc = pool.get(key)
        return {
            "data": stc.data,
            "vertices": stc.vertices,
            "tmin": stc.tmin,
            "tstep": stc.tstep,
            "subject": SUBJECT,
        }

    return values


def _tfr_values(key: str, **extra: Any) -> Callable[[DataPool, Any], dict]:
    return lambda pool, receiver: {**pool._tfr_kwargs(key), **extra}


def _spectrum_values(key: str) -> Callable[[DataPool, Any], dict]:
    def values(pool: DataPool, receiver: Any) -> dict:
        spectrum = pool.get(key)
        return {
            "data": spectrum.get_data(exclude=()),
            "info": spectrum.info,
            "freqs": spectrum.freqs,
        }

    return values


def _surface(pool: DataPool, receiver: Any) -> dict:
    points, triangles = mne.read_surface(pool.bem_dir / "inner_skull.surf")
    return {"points": points, "triangles": triangles, "n_triangles": 500}


def _sklearn(module: str, name: str, **kwargs: Any) -> Callable:
    from importlib import import_module

    return lambda pool, receiver: getattr(import_module(module), name)(**kwargs)


MEAS_DATE = datetime(2020, 1, 1, tzinfo=timezone.utc)
TFR = {"method": "morlet", "freqs": _value(np.array([20.0, 30.0])), "n_cycles": 2}
CHPI_INFO = {"info": lambda pool, receiver: pool.get("chpi_raw").info}
TR_EVENTS = _value(np.arange(0, 450, 50))
SCALED = "fsaverage_scaled"
WHITE_MATTER = "Left-Cerebral-White-Matter"

# Values by node name, or by method name for all classes (".pick_types").
# A callable takes the pool and the receiver of a method and returns the value;
# a callable for the whole node returns all its values.
NODE_VALUES: dict[str, Any] = {
    # Methods of several classes
    ".add_channels": {"add_list": lambda pool, inst: [_renamed_channel(inst)]},
    ".add_reference_channels": {"ref_channels": "AUDIT REF"},
    ".pick_types": {"meg": True},
    ".set_meas_date": {"meas_date": MEAS_DATE},
    ".compute_tfr": TFR,
    ".drop": {"indices": [0]},
    ".plot_psd_topo": {"fmax": 40.0},
    ".savgol_filter": {"h_freq": 20.0},
    ".project": {"directions": "pca"},
    # The default method of mne 1.13, None, fails
    ".interpolate_to": {
        "sensors": lambda pool, inst: mne.channels.make_standard_montage(
            "standard_1020"
        ),
        "method": "spline",
    },
    # Constructors and their methods
    "Raw": {"fname": lambda pool, inst: str(pool.bids_path.fpath)},
    "Evoked": {"fname": lambda pool, inst: str(pool._path("ave")), "condition": 0},
    "Annotations": {"onset": [0.5], "duration": [0.1], "description": ["audit"]},
    "Annotations.append": {"onset": [0.5], "duration": [0.1], "description": ["audit"]},
    "HEDAnnotations": {
        "onset": [0.5],
        "duration": [0.1],
        "description": ["audit"],
        "hed_string": ["Sensory-event"],
    },
    "HEDAnnotations.append": {
        "onset": [0.5],
        "duration": [0.1],
        "description": ["audit"],
        "hed_string": ["Sensory-event"],
    },
    "HEDAnnotations.delete": {"idx": 0},
    "HEDAnnotations.rename": {"mapping": {"audit": "renamed"}},
    "HEDAnnotations.set_durations": {"mapping": 0.2},
    "AcqParserFIF": CHPI_INFO,
    "AcqParserFIF.get_condition": {
        "raw": _pool("chpi_raw"),
        "condition": lambda pool, parser: parser.categories[0]["comment"],
    },
    "Calibration": lambda pool, inst: dict(pool.get("calibration")),
    "ClickableImage": {"imdata": _value(np.eye(10))},
    "ClickableImage.onclick": {"event": _value(_click(1.0, 1.0))},
    "ColormapRange": {"kind": "stc", "fmin": 0.0, "fmid": 0.5, "fmax": 1.0},
    "Contours": {"kind": "field_strength_meg", "contours": ["-1e-13", "1e-13"]},
    "PlaybackSpeed": {"speed": 0.1},
    "TimeChange": {"time": 0.1},
    "VertexSelect": {"hemi": "lh", "vertex_id": 0},
    "CrossSpectralDensity": lambda pool, inst: {
        "data": pool.get("csd")._data,
        "ch_names": pool.get("csd").ch_names,
        "frequencies": pool.get("csd").frequencies,
        "n_fft": pool.get("csd").n_fft,
    },
    "CrossSpectralDensity.get_data": {"frequency": 20.0},
    "CrossSpectralDensity.pick_frequency": {"freq": 20.0},
    "AverageTFR": {"inst": _pool("evoked"), **TFR},
    "EpochsTFR": {"inst": _pool("epochs"), **TFR},
    "RawTFR": {"inst": _pool("raw"), **TFR},
    "AverageTFRArray": _tfr_values("average_tfr", nave=1),
    "EpochsTFRArray": _tfr_values("epochs_tfr"),
    "RawTFRArray": _tfr_values("raw_tfr"),
    "RawTFR.apply_baseline": {"baseline": (0.0, 1.0)},
    "RawTFRArray.apply_baseline": {"baseline": (0.0, 1.0)},
    "Spectrum": {
        "inst": _pool("raw"),
        "method": "welch",
        "fmin": 0.0,
        "fmax": 40.0,
        "tmin": None,
        "tmax": None,
        "picks": None,
        "exclude": "bads",
        "proj": False,
        "remove_dc": True,
        "reject_by_annotation": True,
        "n_jobs": 1,
    },
    "EpochsSpectrum": {
        "inst": _pool("epochs"),
        "method": "welch",
        "fmin": 0.0,
        "fmax": 40.0,
        "tmin": None,
        "tmax": None,
        "picks": None,
        "exclude": "bads",
        "proj": False,
        "remove_dc": True,
        "n_jobs": 1,
    },
    "SpectrumArray": _spectrum_values("spectrum"),
    "EpochsSpectrumArray": _spectrum_values("epochs_spectrum"),
    "combine_spectrum": {
        "all_spectrum": lambda pool, inst: [
            pool.get("epochs_spectrum").average(),
            pool.get("epochs_spectrum").average(),
        ],
        "weights": "equal",
    },
    "combine_evoked": {"weights": "equal"},
    "SourceSpaces": {"source_spaces": lambda pool, inst: list(pool.get("src"))},
    "SourceSpaces.export_volume": {"fname": "audit.nii.gz"},
    "Transform": {"fro": "head", "to": "mri", "trans": _value(np.eye(4))},
    "Layout": lambda pool, inst: {
        "box": (0.0, 1.0, 0.0, 1.0),
        "pos": pool.get("layout").pos,
        "names": pool.get("layout").names,
        "ids": pool.get("layout").ids,
        "kind": "audit",
    },
    "Label": lambda pool, inst: {
        "vertices": pool.get("label").vertices,
        "hemi": "lh",
        "subject": SUBJECT,
    },
    "Label.morph": {"subject_to": SUBJECT, "subject_from": SUBJECT},
    "Label.get_tris": {
        "tris": lambda pool, inst: pool.get("src")[0]["use_tris"],
        "vertices": lambda pool, inst: pool.get("src")[0]["vertno"],
    },
    "Label.fill": {"src": _pool("src")},
    "Report.add_code": {"code": "print('audit')", "title": "Audit"},
    "Report.add_custom_css": {"css": "p {color: black;}"},
    "Report.add_custom_js": {"js": "console.log('audit');"},
    "Report.add_html": {"html": "<p>Audit</p>", "title": "Audit"},
    "Report.add_image": {"image": _pool("image_path"), "title": "Audit"},
    "Report.parse_folder": {
        "data_path": lambda pool, inst: str(pool.derivatives),
        "pattern": "*_ave.fif",
        "render_bem": False,
    },
    "Report.reorder": {"order": [0]},
    # Brain
    "Brain.add_foci": {"coords": [[-40.0, -20.0, 40.0]], "hemi": "lh"},
    "Brain.add_text": {"x": 0.1, "y": 0.9, "text": "Audit"},
    "Brain.add_annotation": {"annot": "aparc"},
    "Brain.add_data": lambda pool, inst: {
        "array": pool.get("stc").lh_data,
        "vertices": pool.get("stc").lh_vertno,
        "hemi": "lh",
    },
    "Brain.add_head": {"dense": False},
    "Brain.add_label": {"label": _pool("label")},
    "Brain.set_surf": {"surf": "inflated"},
    "Brain.set_cortex_alpha": {"alpha": 0.5},
    "Brain.set_cortex_colormap": {"cortex": "classic"},
    "Brain.set_playback_speed": {"speed": 0.1},
    "Brain.set_silhouette_line_width": {"line_width": 2.0},
    "Brain.set_data_smoothing": {"n_steps": 2},
    "Brain.set_time": {"time": 0.05},
    "Brain.set_time_point": {"time_idx": 0},
    "Brain.set_time_interpolation": {"interpolation": "linear"},
    "Brain.plot_time_course": {
        "hemi": "lh",
        "vertex_id": lambda pool, inst: int(pool.get("stc").lh_vertno[0]),
        "color": "r",
    },
    "Brain.save_movie": {"filename": "audit.mp4", "time_dilation": 20.0},
    "Brain.save_image": {"filename": "audit_brain.png"},
    "link_brains": {
        "brains": lambda pool, inst: [
            pool.get("brain_viewer"),
            pool.get("brain_viewer"),
        ]
    },
    # Coregistration
    "Coregistration.omit_head_shape_points": {"distance": 0.005},
    "Coregistration.set_fid_match": {"match": "nearest"},
    "Coregistration.set_fid_point": {"name": "lpa", "point": [-0.07, 0.0, 0.0]},
    "Coregistration.set_grow_hair": {"value": 0.0},
    "Coregistration.set_rotation": {"rot": [0.0, 0.0, 0.0]},
    "Coregistration.set_scale": {"sca": [1.0, 1.0, 1.0]},
    "Coregistration.set_scale_mode": {"scale_mode": "uniform"},
    "Coregistration.set_subjects_dir": {
        "subjects_dir": lambda pool, inst: pool.subjects_dir
    },
    "Coregistration.set_translation": {"tra": [0.0, 0.0, 0.0]},
    # Channels, montages, layouts and figures
    "DigMontage.add_estimated_fiducials": {
        "subject": SUBJECT,
        "subjects_dir": lambda pool, inst: pool.subjects_dir,
    },
    "Raw.apply_gradient_compensation": {"grade": 0},
    "Raw.rescale": {
        "scalings": lambda pool, raw: dict.fromkeys(
            raw.get_channel_types(unique=True), 1.0
        )
    },
    "Raw.export": {"fname": "audit-raw.edf"},
    "Epochs.export": {"fname": "audit-epo.set"},
    "Evoked.export": {"fname": "audit-ave.mff", "overwrite": True},
    "export_evokeds": {
        "fname": "audit-ave.mff",
        "overwrite": True,
        "evoked": lambda pool, inst: [pool.get("evoked_egi")],
    },
    "export_evokeds_mff": {
        "fname": "audit-ave.mff",
        "overwrite": True,
        "evoked": lambda pool, inst: [pool.get("evoked_egi")],
    },
    "export_raw": {"fname": "audit-raw.edf", "raw": _pool("raw_eeg")},
    "export_epochs": {"fname": "audit-epo.set"},
    "Evoked.get_peak": {"ch_type": "mag"},
    "Evoked.plot_field": {"surf_maps": _pool("surf_maps")},
    "plot_evoked_field": {"surf_maps": _pool("surf_maps")},
    "EvokedField": {"evoked": _pool("evoked"), "surf_maps": _pool("surf_maps")},
    "EvokedField.set_contour_line_opacity": {"opacity": 0.5},
    "EvokedField.set_contour_line_width": {"line_width": 2.0},
    "EvokedField.set_contours": {"n_contours": 5},
    "EvokedField.set_time": {"time": 0.05},
    "EvokedField.set_vmax": {"vmax": 1e-12, "kind": "meg"},
    "make_field_map": {"trans": _pool("trans")},
    "combine_channels": {
        "inst": _pool("raw_eeg"),
        "groups": {"left": [0, 1], "right": [2, 3]},
    },
    "combine_event_ids": {
        "old_event_ids": ["Auditory/Left", "Auditory/Right"],
        "new_event_id": {"Auditory": 12},
    },
    "compute_current_source_density": {"inst": _pool("raw_eeg")},
    "compute_distance_to_sensors": {"trans": _pool("trans")},
    "equalize_channels": {
        "instances": lambda pool, inst: [
            pool.get("raw"),
            pool.get("raw").copy().drop_channels(pool.get("raw").ch_names[:2]),
        ]
    },
    "find_bad_channels_lof": {"picks": "mag"},
    "find_ch_adjacency": {"ch_type": "mag"},
    "generate_2d_layout": {
        "xy": lambda pool, inst: pool.get("layout").pos[:, :2] * 100,
        "ch_names": lambda pool, inst: pool.get("layout").names,
    },
    "interpolate_bridged_electrodes": {
        "inst": _pool("raw_eeg"),
        "bridged_idx": [(0, 1)],
    },
    "make_grid_layout": {"picks": "eeg"},
    "make_standard_montage": {"kind": "standard_1020"},
    "pick_channels": {
        "include": lambda pool, inst: pool.get("ch_names")[:3],
        "exclude": [],
    },
    "pick_channels_regexp": {
        "ch_names": lambda pool, inst: pool.get("raw").ch_names,
        "regexp": "MEG 01.*",
    },
    "pick_info": {"sel": [0, 1, 2]},
    "pick_types_forward": {"orig": _pool("fwd"), "meg": True},
    "pick_channels_forward": {
        "orig": _pool("fwd"),
        "include": lambda pool, inst: pool.get("fwd")["info"]["ch_names"][:10],
    },
    "plot_arrowmap": {
        "data": lambda pool, inst: pool.get("evoked_mag").data[:, 20],
        "info_from": lambda pool, inst: pool.get("evoked_mag").info,
    },
    "plot_ch_adjacency": lambda pool, inst: {
        "info": pool.get("evoked_mag").info,
        "adjacency": pool.get("adjacency"),
        "ch_names": pool.get("evoked_mag").ch_names,
    },
    "plot_bridged_electrodes": lambda pool, inst: {
        "info": pool.get("raw_eeg").info,
        "bridged_idx": [(0, 1)],
        "ed_matrix": np.ones((2, *[len(pool.get("raw_eeg").ch_names)] * 2)),
    },
    "plot_channel_labels_circle": lambda pool, inst: {
        "labels": {
            name: [region]
            for name, region in zip(
                pool.get("raw_eeg").ch_names[:4], ["left", "left", "right", "right"]
            )
        },
        "colors": {"left": "red", "right": "blue"},
    },
    "plot_topomap": lambda pool, inst: {
        "data": pool.get("evoked_mag").data[:, 20],
        "pos": pool.get("evoked_mag").info,
    },
    "read_layout": {"fname": "Vectorview-all"},
    "read_vectorview_selection": {"name": "Left-temporal"},
    "set_bipolar_reference": {
        "inst": _pool("raw_eeg"),
        "anode": ["EEG 001"],
        "cathode": ["EEG 002"],
    },
    "set_3d_backend": {"backend_name": "pyvistaqt"},
    "use_3d_backend": {"backend_name": "pyvistaqt"},
    "set_browser_backend": {"backend_name": "matplotlib"},
    "use_browser_backend": {"backend_name": "matplotlib"},
    "create_3d_figure": {"size": (300, 300)},
    "clear_3d_figure": {"figure": _pool("figure_3d")},
    "close_3d_figure": {"figure": _pool("figure_3d")},
    "set_3d_title": {"figure": _pool("figure_3d"), "title": "Audit"},
    "set_3d_view": {"figure": _pool("figure_3d")},
    "snapshot_brain_montage": {"fig": _pool("alignment"), "montage": _pool("montage")},
    "add_background_image": {"fig": _figure, "im": _value(np.eye(10))},
    "plot_brain_colorbar": {
        "ax": lambda pool, inst: _figure(pool, inst).add_subplot(),
        "clim": {"kind": "value", "lims": [0, 1, 2]},
    },
    "circular_layout": {"node_names": ["a", "b", "c"], "node_order": ["a", "b", "c"]},
    "publish": {
        "fig": _figure,
        "event": lambda pool, inst: mne.viz.ui_events.TimeChange(time=0.1),
    },
    "subscribe": {
        "fig": _figure,
        "event_name": "time_change",
        "callback": _value(lambda event: None),
    },
    "unsubscribe": {"fig": _figure, "event_names": "time_change"},
    # Events and annotations
    "annotate_amplitude": {"raw": _pool("raw_eeg"), "peak": {"eeg": 500e-6}},
    "annotate_muscle_zscore": {"filter_freq": (30.0, 70.0), "ch_type": "mag"},
    "concatenate_events": lambda pool, inst: {
        "events": [pool.get("events"), pool.get("events")],
        "first_samps": [0, 1000],
        "last_samps": [999, 1999],
    },
    "define_target_events": {
        "reference_id": 1,
        "target_id": 3,
        "sfreq": 150.0,
        "tmin": 0.0,
        "tmax": 2.0,
        "new_id": 99,
        "fill_na": 98,
    },
    "match_event_names": {"event_names": _pool("event_id"), "keys": ["Auditory"]},
    "merge_events": {"ids": [1, 2], "new_id": 12},
    "shift_time_events": {"ids": [1], "tshift": 0.1, "sfreq": 150.0},
    "plot_drop_log": {"drop_log": lambda pool, inst: pool.get("epochs").drop_log},
    # Preprocessing
    "ICA.plot_scores": {"scores": _value(np.linspace(0, 1, 5))},
    "plot_ica_scores": {"scores": _value(np.linspace(0, 1, 5))},
    "ICA.score_sources": {"target": "EOG 061"},
    "ICA.find_bads_ref": {"inst": _pool("ctf_raw")},
    "ica_find_eog_events": {
        "eog_source": lambda pool, inst: (
            pool.get("ica").get_sources(pool.get("raw")).get_data()[0]
        )
    },
    "ica_find_ecg_events": {
        "ecg_source": lambda pool, inst: (
            pool.get("ica").get_sources(pool.get("raw")).get_data()[0]
        )
    },
    "corrmap": {
        "ch_type": "mag",
        "icas": lambda pool, inst: [pool.get("ica"), pool.get("ica")],
        "template": (0, 0),
    },
    "infomax": {"data": lambda pool, inst: pool.get("raw_eeg").get_data()[:8].T},
    "oversampled_temporal_projection": {"raw": _pool("raw_eeg"), "duration": 1.0},
    "compute_fine_calibration": {"raw": _pool("raw_erm"), "t_window": 1.0},
    # Heart beats every 0.8 s
    "apply_pca_obs": {
        "raw": _pool("raw_eeg"),
        "picks": lambda pool, inst: pool.get("raw_eeg").ch_names[:2],
        "qrs_times": _value(np.arange(0.5, 5.5, 0.8)),
    },
    "GradientRemover": lambda pool, inst: {
        "eeg_data": pool.get("raw_bv").get_data(picks="eeg"),
        "tr_events": np.arange(0, 450, 50),
    },
    "GradientRemover.get_tr": {"n": 0},
    "GradientRemover.get_tr_corrected": {"n": 0},
    "GradientRemover.get_tr_detrended": {"n": 0},
    "GradientRemover.get_tr_template": {"n": 0},
    "remove_fmri_gradient_artifact": {"raw": _pool("raw_bv"), "tr_events": TR_EVENTS},
    "realign_raw": {
        "raw": _pool("raw"),
        "other": lambda pool, inst: pool.get("raw").copy(),
        "t_raw": [0.5, 2.0, 4.0],
        "t_other": [0.5, 2.0, 4.0],
    },
    "make_montage_volume": {
        "montage": _pool("montage_mri"),
        "base_image": _pool("static"),
    },
    "get_montage_volume_labels": {"montage": _pool("montage_mri"), "subject": SUBJECT},
    "warp_montage": {
        "montage": _pool("montage_mri"),
        "reg_affine": _value(np.eye(4)),
        "sdr_morph": None,
    },
    "apply_volume_registration": {"reg_affine": _value(np.eye(4)), "sdr_morph": None},
    "apply_volume_registration_points": {
        "reg_affine": _value(np.eye(4)),
        "sdr_morph": None,
    },
    # cHPI and head movements
    "add_chpi": {"raw": _pool("chpi_raw")},
    "compute_chpi_amplitudes": {"raw": _pool("chpi_raw")},
    "compute_chpi_snr": {"raw": _pool("chpi_raw")},
    "filter_chpi": {"raw": _pool("chpi_raw")},
    "get_active_chpi": {"raw": _pool("chpi_raw")},
    "get_chpi_info": CHPI_INFO,
    # Without the coil data to fit amplitudes, which tiny_bids leaves out
    "refit_hpi": {
        "info": lambda pool, inst: pool.get("chpi_raw").info.copy(),
        "amplitudes": False,
    },
    "compute_dev_head_t": {"montage": _pool("montage_hpi")},
    "compute_chpi_locs": {**CHPI_INFO, "chpi_amplitudes": _pool("chpi_amplitudes")},
    "compute_head_pos": {**CHPI_INFO, "chpi_locs": _pool("chpi_locs")},
    "plot_chpi_snr": {
        "snr_dict": lambda pool, inst: mne.chpi.compute_chpi_snr(pool.get("chpi_raw"))
    },
    "plot_head_positions": {"pos": _pool("head_pos")},
    "average_movements": {
        "epochs": _pool("chpi_epochs"),
        "head_pos": _pool("head_pos"),
    },
    "compute_average_dev_head_t": {"raw": _pool("chpi_raw"), "pos": _pool("head_pos")},
    "extract_chpi_locs_ctf": {"raw": _pool("ctf_raw")},
    # fNIRS and eye tracking
    "optical_density": {"raw": _pool("nirs_raw")},
    "beer_lambert_law": {"raw": _pool("nirs_od")},
    "scalp_coupling_index": {"raw": _pool("nirs_od")},
    "temporal_derivative_distribution_repair": {"raw": _pool("nirs_od")},
    "find_blinks": {"inst": _pool("eyetrack_raw")},
    "plot_gaze": {"epochs": _pool("eyetrack_epochs"), "width": 1920, "height": 1080},
    "convert_units": {"inst": _pool("eyetrack_raw"), "to": "radians"},
    # Decoding
    "SPoC.fit": {"y": lambda pool, inst: np.linspace(0.0, 1.0, len(pool.get("X")))},
    "SPoC.fit_transform": {
        "y": lambda pool, inst: np.linspace(0.0, 1.0, len(pool.get("X")))
    },
    "CSP.inverse_transform": {"X": lambda pool, csp: csp.transform(pool.get("X"))},
    "CSP.fit_transform": {"X": _pool("X"), "y": _pool("y")},
    "SPoC.inverse_transform": {"X": lambda pool, spoc: spoc.transform(pool.get("X"))},
    "Scaler": {"scalings": "mean"},
    "Xdawn.fit": {"epochs": _pool("epochs_decoding")},
    "Xdawn.apply": {"inst": _pool("epochs_decoding")},
    "XdawnTransformer": {
        "info": lambda pool, inst: pool.get("epochs_decoding").info,
        "signal_cov": None,
    },
    "XdawnTransformer.fit": {"X": _pool("X"), "y": _pool("y")},
    "EMS.fit": {"X": _pool("X"), "y": _pool("y")},
    "compute_ems": {
        "epochs": _pool("epochs_binary"),
        "conditions": ["Auditory", "Visual"],
    },
    "LinearModel.fit": {"X": _pool("X_2d")},
    "UnsupervisedSpatialFilter": {
        "estimator": _sklearn("sklearn.decomposition", "PCA", n_components=2)
    },
    "Vectorizer.inverse_transform": {"X": _pool("X_2d")},
    "CSP.plot_filters": {"info": lambda pool, inst: pool.get("epochs_decoding").info},
    "CSP.plot_patterns": {"info": lambda pool, inst: pool.get("epochs_decoding").info},
    "SPoC.plot_filters": {"info": lambda pool, inst: pool.get("epochs_decoding").info},
    "SPoC.plot_patterns": {"info": lambda pool, inst: pool.get("epochs_decoding").info},
    "ReceptiveField.fit": {"X": _pool("X_rf"), "y": _pool("y_rf")},
    "ReceptiveField.predict": {"X": _pool("X_rf")},
    "ReceptiveField.score": {"X": _pool("X_rf"), "y": _pool("y_rf")},
    "TimeDelayingRidge.fit": {"X": _pool("X_rf"), "y": _pool("y_rf")},
    "TimeDelayingRidge.predict": {"X": _pool("X_rf")},
    "SSD.fit": {"X": lambda pool, inst: pool.get("raw_eeg").get_data(), "y": None},
    "SSD.fit_transform": {
        "X": lambda pool, inst: pool.get("raw_eeg").get_data(),
        "y": None,
    },
    "SSD.transform": {"X": lambda pool, inst: pool.get("raw_eeg").get_data()},
    "SSD.apply": {"X": lambda pool, inst: pool.get("raw_eeg").get_data()},
    "UnsupervisedSpatialFilter.inverse_transform": {
        "X": lambda pool, usf: usf.transform(pool.get("X"))
    },
    "TimeFrequency": {"freqs": [20.0, 30.0], "sfreq": 150.0, "n_cycles": 2},
    "ReceptiveField": {"tmin": -0.02, "tmax": 0.02, "sfreq": 150.0, "estimator": 1.0},
    "TimeDelayingRidge": {"tmin": -0.02, "tmax": 0.02, "sfreq": 150.0, "alpha": 1.0},
    "SSD": lambda pool, inst: {
        "info": pool.get("raw_eeg").info,
        "filt_params_signal": {
            "l_freq": 8.0,
            "h_freq": 12.0,
            "l_trans_bandwidth": 1.0,
            "h_trans_bandwidth": 1.0,
        },
        "filt_params_noise": {
            "l_freq": 6.0,
            "h_freq": 14.0,
            "l_trans_bandwidth": 1.0,
            "h_trans_bandwidth": 1.0,
        },
    },
    "SSD.get_spectral_ratio": {
        "ssd_sources": lambda pool, ssd: ssd.transform(pool.get("raw_eeg").get_data())
    },
    "cross_val_multiscore": {
        "y": _pool("y"),
        "estimator": lambda pool, inst: __import__(
            "sklearn.pipeline"
        ).pipeline.make_pipeline(
            mne.decoding.Vectorizer(),
            __import__("sklearn.linear_model").linear_model.LogisticRegression(),
        ),
        "cv": 2,
    },
    "get_coef": {"estimator": _pool("csp"), "attr": "filters_"},
    "get_spatial_filter_from_estimator": {
        "estimator": _pool("csp"),
        "info": lambda pool, inst: pool.get("epochs_decoding").info,
    },
    "SpatialFilter": lambda pool, inst: {
        "info": pool.get("epochs_decoding").info,
        "filters": pool.get("csp").filters_,
        "patterns": pool.get("csp").patterns_,
    },
    "plot_regression_weights": {"model": _pool("eog_regression"), "ch_type": "eeg"},
    "EOGRegression.plot": {"ch_type": "eeg"},
    "linear_regression": lambda pool, inst: {
        "inst": pool.get("epochs"),
        "design_matrix": np.c_[np.ones(len(pool.get("y"))), pool.get("y")],
        "names": ["intercept", "visual"],
    },
    # Statistics
    "bonferroni_correction": {"pval": _value(np.array([0.01, 0.2, 0.04]))},
    "fdr_correction": {"pvals": _value(np.array([0.01, 0.2, 0.04]))},
    "bootstrap_confidence_interval": {"arr": _pool("X_2d")},
    "permutation_t_test": {"X": _pool("X_2d")},
    "ttest_ind_no_p": {
        "a": _pool("X_2d"),
        "b": lambda pool, inst: pool.get("X_2d") + 1,
    },
    "f_mway_rm": {
        "data": lambda pool, inst: pool.get("X")[:, :4],
        "factor_levels": [2, 2],
    },
    "f_threshold_mway_rm": {"n_subjects": 9, "factor_levels": [2, 2]},
    # Filtering and time-frequency analysis
    "construct_iir_filter": {
        "iir_params": {"order": 4, "ftype": "butter"},
        "f_pass": 30.0,
        "sfreq": 150.0,
        "btype": "lowpass",
    },
    "estimate_ringing_samples": {
        "system": lambda pool, inst: __import__("scipy.signal").signal.butter(4, 0.2)
    },
    "notch_filter": {"x": _eeg_signal, "Fs": 150.0, "freqs": [50.0]},
    "resample": {"x": _eeg_signal, "up": 2.0, "down": 1.0},
    "plot_filter": {
        "h": lambda pool, inst: mne.filter.create_filter(None, 150.0, None, 30.0),
        "sfreq": 150.0,
    },
    "plot_ideal_filter": {"freq": [0.0, 30.0, 40.0, 75.0], "gain": [1, 1, 0, 0]},
    "psd_array_multitaper": {"x": _eeg_signal, "sfreq": 150.0},
    "psd_array_welch": {"x": _eeg_signal, "sfreq": 150.0},
    "cwt": {
        "X": _eeg_signal,
        "Ws": lambda pool, inst: mne.time_frequency.morlet(150.0, [20.0], n_cycles=2),
    },
    "dpss_windows": {"N": 64, "half_nbw": 2.0, "Kmax": 3},
    "fwhm": {"freq": 10.0, "n_cycles": 7},
    "stft": {"x": _eeg_signal, "wsize": 16},
    "stftfreq": {"wsize": 16, "sfreq": 150.0},
    "istft": {
        "X": lambda pool, inst: mne.time_frequency.stft(_eeg_signal(pool, inst), 16),
        "tstep": 8,
        "Tx": lambda pool, inst: pool.get("raw_eeg").n_times,
    },
    "tfr_morlet": {"freqs": [20.0, 30.0], "n_cycles": 2},
    "tfr_multitaper": {"freqs": [20.0, 30.0], "n_cycles": 2},
    "tfr_array_morlet": {"freqs": [20.0, 30.0], "n_cycles": 2, "sfreq": 150.0},
    "plot_tfr_topomap": {"tfr": _pool("average_tfr")},
    "peak_finder": {"x0": lambda pool, inst: pool.get("raw_eeg").get_data()[0]},
    # Source modeling
    "fit_dipole": {"trans": _pool("trans")},
    "distance_to_bem": {"pos": lambda pool, inst: pool.get("dipole").pos},
    "make_forward_dipole": {
        "bem": lambda pool, inst: mne.make_sphere_model(
            "auto", "auto", pool.get("info")
        )
    },
    "make_stc_from_dipoles": {
        "dipoles": lambda pool, inst: [pool.get("dipole_fixed_position")],
        "src": _pool("src"),
    },
    "head_to_mni": {
        "pos": lambda pool, inst: pool.get("dipole").pos,
        "subject": SUBJECT,
        "mri_head_t": _pool("mri_head_t"),
    },
    "head_to_mri": {
        "pos": lambda pool, inst: pool.get("dipole").pos,
        "subject": SUBJECT,
        "mri_head_t": _pool("mri_head_t"),
    },
    "Dipole.to_volume_labels": {"subject": SUBJECT},
    "make_lcmv": {"noise_cov": _pool("cov")},
    "make_dics": {"noise_csd": _pool("csd"), "rank": "info"},
    "apply_dics": {"filters": _pool("dics_filters")},
    "apply_dics_epochs": {"filters": _pool("dics_filters")},
    "apply_dics_csd": {"filters": _pool("dics_filters_freqs")},
    "apply_dics_tfr_epochs": {
        "epochs_tfr": _pool("complex_epochs_tfr"),
        "filters": _pool("dics_filters_freqs"),
    },
    "apply_inverse_tfr_epochs": {"epochs_tfr": _pool("complex_epochs_tfr")},
    "apply_inverse_cov": {"cov": _pool("cov_full")},
    "regularize": {"cov": _pool("cov_full")},
    "compute_whitener": {"info": _pool("info")},
    "prepare_noise_cov": {"ch_names": lambda pool, inst: pool.get("cov").ch_names[:10]},
    "prepare_inverse_operator": {"orig": _pool("inv"), "nave": 1, "lambda2": 1 / 9},
    "compute_covariance": {"inst": _pool("epochs")},
    "plot_cov": {"cov": _pool("cov_full")},
    "Report.add_covariance": {"cov": _pool("cov_full"), "title": "Audit"},
    "compute_orient_prior": {
        "forward": lambda pool, inst: mne.convert_forward_solution(
            pool.get("fwd"), surf_ori=True
        )
    },
    "compute_source_morph": {"spacing": 3},
    "compute_source_psd": {"n_fft": 128},
    "source_induced_power": {"freqs": [20.0, 30.0], "n_cycles": 2},
    "source_band_induced_power": {"bands": {"beta": (20.0, 30.0)}, "n_cycles": 2},
    "gamma_map": {"alpha": 0.5},
    "tf_mixed_norm": {"alpha": 40.0, "l1_ratio": 0.03, "maxit": 10},
    "get_cross_talk": {"resmat": _pool("resmat"), "idx": [0]},
    "get_point_spread": {"resmat": _pool("resmat"), "idx": [0]},
    "resolution_metrics": {
        "resmat": _pool("resmat_fixed"),
        "src": lambda pool, inst: pool.get("fwd")["src"],
        "function": "psf",
        "metric": "peak_err",
    },
    "peak_position_error": {
        "stc_true": _pool("stc_single"),
        "src": lambda pool, inst: pool.get("fwd")["src"],
    },
    "spatial_deviation_error": {
        "stc_true": _pool("stc_single"),
        "src": lambda pool, inst: pool.get("fwd")["src"],
    },
    "labels_to_stc": {"values": _value(np.arange(4.0))},
    "simulate_stc": {"stc_data": _value(np.ones((4, 10))), "tmin": 0.0, "tstep": 0.01},
    "simulate_raw": {
        "stc": _pool("stc"),
        "src": lambda pool, inst: pool.get("fwd")["src"],
        "bem": _pool("bem"),
    },
    "stc_near_sensors": {
        "evoked": lambda pool, inst: (
            pool.get("evoked").copy().pick("eeg", exclude="bads")
        ),
        "src": _pool("src"),
        "picks": "eeg",
    },
    "project_sensors_onto_brain": {
        "info": lambda pool, inst: pool.get("raw_eeg").info,
        "picks": "eeg",
    },
    "summarize_clusters_stc": lambda pool, inst: {
        "clu": pool.get("clusters"),
        "p_thresh": 1.0,
        "tstep": pool.get("stc").tstep,
        "vertices": pool.get("stc").vertices,
    },
    "stc_to_label": {"src": _pool("src")},
    "setup_source_space": {"spacing": "oct3", "add_dist": False},
    "grade_to_tris": {"grade": 3},
    "grade_to_vertices": {"grade": 3},
    "grow_labels": {"seeds": [0], "extents": 10.0, "hemis": 0},
    "random_parcellation": {"n_parcel": 4, "hemi": "lh"},
    "vertex_to_mni": {"vertices": [0, 1], "hemis": 0},
    "read_curvature": {
        "filepath": lambda pool, inst: str(
            pool.subjects_dir / SUBJECT / "surf" / "lh.curv"
        )
    },
    "decimate_surface": _surface,
    "transform_surface_to": {
        "surf": lambda pool, inst: pool.get("surfs")[0],
        "dest": "head",
        "trans": _pool("trans"),
    },
    "spatial_dist_adjacency": {"src": _pool("src_dist"), "dist": 0.05},
    "spatial_inter_hemi_adjacency": {"dist": 0.05},
    "spatio_temporal_dist_adjacency": {
        "src": _pool("src_dist"),
        "n_times": 2,
        "dist": 0.05,
    },
    "spatio_temporal_src_adjacency": {"n_times": 2},
    "spatial_tris_adjacency": {
        "tris": lambda pool, inst: pool.get("src")[0]["use_tris"],
        "remap_vertices": True,
    },
    "spatio_temporal_tris_adjacency": {
        "tris": lambda pool, inst: pool.get("src")[0]["use_tris"],
        "n_times": 2,
        "remap_vertices": True,
    },
    "volume_label_adjacency": {
        "src": _pool("vol_src_label"),
        "subject": SUBJECT,
        "subjects_dir": lambda pool, inst: pool.subjects_dir,
    },
    "scale_mri": {"subject_to": SCALED, "scale": 1.1, "overwrite": True},
    "scale_bem": {"subject_to": _pool("scaled_subject"), "bem_name": "ico3-bem"},
    "scale_labels": {"subject_to": _pool("scaled_subject")},
    "scale_source_space": {
        "subject_to": _pool("scaled_subject"),
        "src_name": "{subject}-oct3-src.fif",
    },
    "write_labels_to_annot": {"parc": "audit", "subject": SUBJECT, "overwrite": True},
    "SourceEstimate.center_of_mass": {"hemi": 0},
    "open_report": {"fname": "audit_report.h5"},
    "parse_config": {"fname": lambda pool, inst: str(pool.derivatives / "audvis.ave")},
    "read_meg_canonical_info": {"system": "neuromag"},
    "LayeredMesh": lambda pool, inst: {
        "renderer": pool.get("brain")._renderer,
        "vertices": pool.get("brain").geo["lh"].coords,
        "triangles": pool.get("brain").geo["lh"].faces,
        "normals": pool.get("brain").geo["lh"].nn,
    },
    "LayeredMesh.update_geometry": lambda pool, mesh: {
        "vertices": mesh._vertices,
        "normals": mesh._normals,
    },
    "LayeredMesh.update_overlay": {"name": "audit", "opacity": 0.8},
    "LayeredMesh.remove_overlay": {"names": "audit"},
    "LayeredMesh.add_overlay": lambda pool, mesh: {
        "scalars": np.linspace(0.0, 1.0, len(mesh._vertices)),
        "colormap": "viridis",
        "rng": [0.0, 1.0],
        "opacity": 0.5,
        "name": "audit",
    },
    "rot_to_quat": {"rot": _value(np.eye(3))},
    "angle_distance_between_rigid": {"a": _value(np.eye(4)), "b": _value(np.eye(4))},
    "compare_fiff": {
        "fname_1": lambda pool, inst: str(pool._path("cov")),
        "fname_2": lambda pool, inst: str(pool._path("cov")),
    },
    "use_coil_def": {
        "fname": lambda pool, inst: str(
            Path(mne.__file__).parent / "data" / "coil_def.dat"
        )
    },
    "VolSourceEstimate.in_label": {
        "label": WHITE_MATTER,
        "mri": _pool("aparc_aseg"),
        "src": _pool("vol_src"),
    },
    "VolVectorSourceEstimate.in_label": {
        "label": WHITE_MATTER,
        "mri": _pool("aparc_aseg"),
        "src": _pool("vol_src"),
    },
    "VolSourceEstimate.extract_label_time_course": {
        "labels": lambda pool, inst: (pool.get("aparc_aseg"), [WHITE_MATTER]),
        "src": _pool("vol_src"),
    },
    "VolVectorSourceEstimate.extract_label_time_course": {
        "labels": lambda pool, inst: (pool.get("aparc_aseg"), [WHITE_MATTER]),
        "src": _pool("vol_src"),
    },
    "SourceEstimate.save_as_surface": {"fname": "audit-surface", "src": _pool("src")},
    "VectorSourceEstimate.save_as_surface": {
        "fname": "audit-surface",
        "src": _pool("src"),
    },
    "VolSourceEstimate.save_as_volume": {
        "fname": "audit.nii.gz",
        "src": _pool("vol_src"),
    },
    "VolVectorSourceEstimate.save_as_volume": {
        "fname": "audit.nii.gz",
        "src": _pool("vol_src"),
    },
    "VolSourceEstimate.as_volume": {"src": _pool("vol_src")},
    "VolVectorSourceEstimate.as_volume": {"src": _pool("vol_src")},
    "VolSourceEstimate.plot": {"src": _pool("vol_src")},
    "VolVectorSourceEstimate.plot": {"src": _pool("vol_src")},
    "VolSourceEstimate.plot_3d": {"src": _pool("vol_src")},
    "VolVectorSourceEstimate.plot_3d": {"src": _pool("vol_src")},
    "MixedSourceEstimate.plot": {"src": _pool("mixed_src"), "surface": "white"},
    "MixedVectorSourceEstimate.plot": {"src": _pool("mixed_src")},
    "MixedSourceEstimate.extract_label_time_course": {"src": _pool("mixed_src")},
    "MixedVectorSourceEstimate.extract_label_time_course": {"src": _pool("mixed_src")},
    "VectorSourceEstimate.transform": {"copy": True},
    "plot_vector_source_estimates": {"stc": _pool("stc_vector")},
    "plot_volume_source_estimates": {"stc": _pool("stc_vol"), "src": _pool("vol_src")},
    # Datasets without large downloads
    "has_dataset": {"name": "testing"},
    "standardize": {"raw": _pool("raw_eeg")},
}
for _kind, _key in (
    ("SourceEstimate", "stc"),
    ("VectorSourceEstimate", "stc_vector"),
    ("VolSourceEstimate", "stc_vol"),
    ("VolVectorSourceEstimate", "stc_vol_vector"),
    ("MixedSourceEstimate", "stc_mixed"),
    ("MixedVectorSourceEstimate", "stc_mixed_vector"),
):
    NODE_VALUES[_kind] = _stc_values(_key)

# Receivers of methods by node or method name, if not the pool value of their
# class
RECEIVERS: dict[str, str] = {
    "Epochs.add_reference_channels": "epochs_noproj",
    "Evoked.add_reference_channels": "evoked_noproj",
    "EpochsTFR.add_reference_channels": "epochs_tfr_noproj",
    "AverageTFR.add_reference_channels": "average_tfr_noproj",
    "BaseTFR.add_reference_channels": "average_tfr_noproj",
    "EpochsSpectrum.add_reference_channels": "epochs_spectrum_noproj",
    "Epochs.del_proj": "epochs_noproj",
    "Evoked.del_proj": "evoked_noproj",
    "Raw.interpolate_to": "raw_eeg",
    "Epochs.interpolate_to": "epochs_eeg",
    "Evoked.interpolate_to": "evoked_eeg",
    "Raw.export": "raw_eeg",
    "Brain.apply_auto_scaling": "brain_data",
    "Brain.restore_user_scaling": "brain_data",
    "Brain.remove_data": "brain_data",
    "Brain.set_data_smoothing": "brain_data",
    "Brain.set_time": "brain_data",
    "Brain.set_time_point": "brain_data",
    "Brain.set_time_interpolation": "brain_data",
    "Brain.save_movie": "brain_data",
    "Brain.plot_time_course": "brain_data",
    "Brain.setup_time_viewer": "brain_data",
    "Brain.remove_text": "brain_text",
    "DigMontage.add_estimated_fiducials": "montage_mri",
    "Label.fill": "label_src",
    "Report.reorder": "report_content",
    "SourceSpaces.export_volume": "vol_src_label",
    "Covariance.plot": "cov_full",
    "Covariance.plot_topomap": "cov_full",
    "DigMontage.add_mni_fiducials": "montage_mni",
    "Brain.set_surf": "brain_viewer",
    "ICA.find_bads_ref": "ctf_ica",
    "Evoked.export": "evoked_egi",
    "LayeredMesh.update_overlay": "layered_mesh_overlay",
    "LayeredMesh.remove_overlay": "layered_mesh_overlay",
}
# Methods of the time viewer
for _method in (
    "help",
    "plot_time_line",
    "toggle_interface",
    "toggle_playback",
    "reset",
    "get_picked_points",
    "plot_time_course",
    "set_playback_speed",
):
    RECEIVERS[f"Brain.{_method}"] = "brain_viewer"
# Plots of single epochs
for _method in ("plot", "plot_joint", "plot_topo", "plot_topomap"):
    for _kind in ("EpochsTFR", "EpochsTFRArray"):
        RECEIVERS[f"{_kind}.{_method}"] = "average_tfr"

# Nodes that are not executed, with the reason. They are left out of the
# configuration.
SKIPPED = {
    "data_path": "Downloads the EyeLink dataset.",
    "fetch_aparc_sub_parcellation": "Downloads a parcellation.",
    "fetch_data": "Downloads the temazepam sleep dataset.",
    "fetch_dataset": "Downloads any dataset.",
    "fetch_file": "Downloads a file of the ERP CORE dataset.",
    "fetch_hcp_mmp_parcellation": "Downloads a parcellation.",
    "fetch_infant_template": "Downloads infant templates.",
    "fetch_phantom": "Downloads a phantom dataset.",
    "load_data": "Downloads the LIMO dataset.",
}

# Nodes that need external software, which the audit does not install. They are
# rendered, but not executed, and kept in the configuration.
_FREESURFER = "Needs FreeSurfer; tested manually."
EXTERNAL = dict.fromkeys(
    (
        "convert_flash_mris",
        "create_default_subject",
        "make_flash_bem",
        "make_scalp_surfaces",
        "make_watershed_bem",
    ),
    _FREESURFER,
)


def _lookup(table: dict[str, Any], node: str) -> Any:
    if node in table:
        return table[node]
    if "." in node:
        return table.get("." + node.rsplit(".", 1)[-1])
    return None


def node_values(node: str, pool: DataPool, receiver: Any) -> dict[str, Any]:
    """Return the values of a node's parameters and inputs from NODE_VALUES."""
    values = _lookup(NODE_VALUES, node) or {}
    if callable(values):
        return values(pool, receiver)
    return {
        name: value(pool, receiver) if callable(value) else value
        for name, value in values.items()
    }


def receiver_key(node: str) -> str | None:
    """Return the pool key of the receiver of a method, if not of its class."""
    return _lookup(RECEIVERS, node)
