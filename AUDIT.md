# Audit of the mne-functions nodes

Generated on 2026-12-11 with mne 1.13.2 by `tests/run_function_node_audit.py`.

Every node is rendered in a node viewer and executed with its default parameters and inputs from the tiny_bids dataset of mne-nodes and its test derivatives (see `tests/audit_data.py`), with a timeout of 120 s. Only the 1213 nodes that pass, and those that need external software and were tested manually, are in the configuration; the others are listed below until they are fixed.

## Summary

| Result | Nodes |
| --- | ---: |
| Audited | 1277 |
| Kept in the configuration | 1218 |
| Failed to render | 0 |
| Executed without errors | 1213 |
| Kept, needs external software and was tested manually | 5 |
| Failed | 43 |
| Not executed, test data could not be computed | 6 |
| Not executed | 9 |
| Timed out | 1 |

## Kept, needs external software and was tested manually

| Node | Reason |
| --- | --- |
| `convert_flash_mris` | Needs FreeSurfer; tested manually. |
| `create_default_subject` | Needs FreeSurfer; tested manually. |
| `make_flash_bem` | Needs FreeSurfer; tested manually. |
| `make_scalp_surfaces` | Needs FreeSurfer; tested manually. |
| `make_watershed_bem` | Needs FreeSurfer; tested manually. |

## Failed

| Node | Reason |
| --- | --- |
| `AverageTFR.add_reference_channels` | TypeError: inst should be Raw, Epochs, or Evoked instead of <class 'mne.time_frequency.tfr.AverageTFR'>. (reference.py:275 add_reference_channels <- channels.py:814 add_reference_channels <- run_function_node_audit.py:273 run) |
| `AverageTFRArray.add_reference_channels` | RuntimeError: Average reference already applied to data. (reference.py:257 add_reference_channels <- channels.py:814 add_reference_channels <- run_function_node_audit.py:273 run) |
| `BaseTFR.add_reference_channels` | TypeError: inst should be Raw, Epochs, or Evoked instead of <class 'mne.time_frequency.tfr.AverageTFR'>. (reference.py:275 add_reference_channels <- channels.py:814 add_reference_channels <- run_function_node_audit.py:273 run) |
| `Brain.set_silhouette_line_width` | RuntimeError: Could not find neighbor for vertex 2562 / 10242. (surface.py:1277 _create_surf_spacing <- surface.py:1232 _decimate_surface_ico_oct <- _brain.py:4069 _add_silhouette) |
| `Dipole.time_as_index` | AttributeError: 'Dipole' object has no attribute 'info' (mixin.py:552 time_as_index <- run_function_node_audit.py:273 run <- run_function_node_audit.py:202 audit) |
| `DipoleFixed.crop` | AttributeError: 'DipoleFixed' object has no attribute '_raw_times' (mixin.py:684 crop <- <decorator-gen-154>:12 crop <- run_function_node_audit.py:273 run) |
| `DipoleFixed.decimate` | TypeError: inst must be an instance of BaseEpochs, Evoked, or BaseTFR, got <class 'mne.dipole.DipoleFixed'> instead. (check.py:703 _validate_type <- mixin.py:730 decimate <- <decorator-gen-155>:12 decimate) |
| `Epochs.reconstruct_proj` | AttributeError: 'EpochsFIF' object has no attribute 'data' (proj.py:677 reconstruct_proj <- <decorator-gen-24>:12 reconstruct_proj <- run_function_node_audit.py:273 run) |
| `EpochsSpectrum.add_channels` | ValueError: All data dimensions except channels must match, got [366 13] != [ 1 13] (channels.py:738 add_channels <- run_function_node_audit.py:273 run <- run_function_node_audit.py:202 audit) |
| `EpochsSpectrum.add_reference_channels` | TypeError: inst should be Raw, Epochs, or Evoked instead of <class 'mne.time_frequency.spectrum.EpochsSpectrum'>. (reference.py:275 add_reference_channels <- channels.py:814 add_reference_channels <- run_function_node_audit.py:273 run) |
| `EpochsSpectrumArray.add_channels` | ValueError: All data dimensions except channels must match, got [366 13] != [ 1 13] (channels.py:738 add_channels <- run_function_node_audit.py:273 run <- run_function_node_audit.py:202 audit) |
| `EpochsSpectrumArray.add_reference_channels` | RuntimeError: Average reference already applied to data. (reference.py:257 add_reference_channels <- channels.py:814 add_reference_channels <- run_function_node_audit.py:273 run) |
| `EpochsSpectrumArray.to_data_frame` | ValueError: cannot reshape array of size 42822 into shape (366,9) (spectrum.py:1053 to_data_frame <- <decorator-gen-167>:12 to_data_frame <- run_function_node_audit.py:273 run) |
| `EpochsTFR.add_reference_channels` | TypeError: inst should be Raw, Epochs, or Evoked instead of <class 'mne.time_frequency.tfr.EpochsTFR'>. (reference.py:275 add_reference_channels <- channels.py:814 add_reference_channels <- run_function_node_audit.py:273 run) |
| `EpochsTFRArray.add_reference_channels` | RuntimeError: Average reference already applied to data. (reference.py:257 add_reference_channels <- channels.py:814 add_reference_channels <- run_function_node_audit.py:273 run) |
| `FilterEstimator.transform` | TypeError: FilterEstimator.transform() missing 1 required positional argument: 'X' (run_function_node_audit.py:273 run <- run_function_node_audit.py:202 audit) |
| `MixedSourceEstimate.transform` | AttributeError: 'MixedSourceEstimate' object has no attribute 'lh_vertno' (source_estimate.py:1424 transform <- run_function_node_audit.py:273 run <- run_function_node_audit.py:202 audit) |
| `MixedVectorSourceEstimate.apply_hilbert` | IndexError: index 3 is out of bounds for axis 1 with size 3 (filter.py:2821 apply_hilbert <- <decorator-gen-151>:12 apply_hilbert <- run_function_node_audit.py:273 run) |
| `MixedVectorSourceEstimate.to_data_frame` | ValueError: Must pass 2-d input. shape=(46, 3, 212) (construction.py:549 _ensure_2d <- construction.py:277 ndarray_to_mgr <- frame.py:814 __init__) |
| `MixedVectorSourceEstimate.transform` | AttributeError: 'MixedVectorSourceEstimate' object has no attribute 'lh_vertno' (source_estimate.py:1424 transform <- run_function_node_audit.py:273 run <- run_function_node_audit.py:202 audit) |
| `PSDEstimator.transform` | TypeError: PSDEstimator.transform() missing 1 required positional argument: 'X' (run_function_node_audit.py:273 run <- run_function_node_audit.py:202 audit) |
| `Raw.reconstruct_proj` | AttributeError: 'Raw' object has no attribute 'data' (proj.py:677 reconstruct_proj <- <decorator-gen-24>:12 reconstruct_proj <- run_function_node_audit.py:273 run) |
| `RawTFR.add_reference_channels` | TypeError: inst should be Raw, Epochs, or Evoked instead of <class 'mne.time_frequency.tfr.RawTFR'>. (reference.py:275 add_reference_channels <- channels.py:814 add_reference_channels <- run_function_node_audit.py:273 run) |
| `RawTFRArray.add_reference_channels` | TypeError: inst should be Raw, Epochs, or Evoked instead of <class 'mne.time_frequency.tfr.RawTFRArray'>. (reference.py:275 add_reference_channels <- channels.py:814 add_reference_channels <- run_function_node_audit.py:273 run) |
| `SSD.fit` | AttributeError: 'SSD' object has no attribute 'R_func' (base.py:230 fit <- ssd.py:268 fit <- run_function_node_audit.py:273 run) |
| `SSD.fit_transform` | AttributeError: 'SSD' object has no attribute 'R_func' (base.py:230 fit <- ssd.py:268 fit <- base.py:907 fit_transform) |
| `Scaler.fit_transform` | TypeError: Scaler.fit_transform() missing 1 required positional argument: 'X' (run_function_node_audit.py:273 run <- run_function_node_audit.py:202 audit) |
| `Scaler.transform` | TypeError: Scaler.transform() missing 1 required positional argument: 'X' (run_function_node_audit.py:273 run <- run_function_node_audit.py:202 audit) |
| `Spectrum.add_reference_channels` | TypeError: inst should be Raw, Epochs, or Evoked instead of <class 'mne.time_frequency.spectrum.Spectrum'>. (reference.py:275 add_reference_channels <- channels.py:814 add_reference_channels <- run_function_node_audit.py:273 run) |
| `SpectrumArray.add_reference_channels` | TypeError: inst should be Raw, Epochs, or Evoked instead of <class 'mne.time_frequency.spectrum.SpectrumArray'>. (reference.py:275 add_reference_channels <- channels.py:814 add_reference_channels <- run_function_node_audit.py:273 run) |
| `VectorSourceEstimate.apply_hilbert` | IndexError: index 3 is out of bounds for axis 1 with size 3 (filter.py:2821 apply_hilbert <- <decorator-gen-151>:12 apply_hilbert <- run_function_node_audit.py:273 run) |
| `VectorSourceEstimate.to_data_frame` | ValueError: Must pass 2-d input. shape=(46, 3, 132) (construction.py:549 _ensure_2d <- construction.py:277 ndarray_to_mgr <- frame.py:814 __init__) |
| `VolSourceEstimate.transform` | AttributeError: 'VolSourceEstimate' object has no attribute 'lh_vertno' (source_estimate.py:1424 transform <- run_function_node_audit.py:273 run <- run_function_node_audit.py:202 audit) |
| `VolVectorSourceEstimate.apply_hilbert` | IndexError: index 3 is out of bounds for axis 1 with size 3 (filter.py:2821 apply_hilbert <- <decorator-gen-151>:12 apply_hilbert <- run_function_node_audit.py:273 run) |
| `VolVectorSourceEstimate.to_data_frame` | ValueError: Must pass 2-d input. shape=(46, 3, 80) (construction.py:549 _ensure_2d <- construction.py:277 ndarray_to_mgr <- frame.py:814 __init__) |
| `VolVectorSourceEstimate.transform` | AttributeError: 'VolVectorSourceEstimate' object has no attribute 'lh_vertno' (source_estimate.py:1424 transform <- run_function_node_audit.py:273 run <- run_function_node_audit.py:202 audit) |
| `Xdawn.inverse_transform` | NotImplementedError: See Xdawn.apply() (xdawn.py:584 inverse_transform <- run_function_node_audit.py:273 run <- run_function_node_audit.py:202 audit) |
| `Xdawn.transform` | TypeError: Xdawn.transform() missing 1 required positional argument: 'X' (run_function_node_audit.py:273 run <- run_function_node_audit.py:202 audit) |
| `XdawnTransformer.fit` | AttributeError: 'XdawnTransformer' object has no attribute 'R_func' (base.py:245 fit <- xdawn.py:192 fit <- run_function_node_audit.py:273 run) |
| `extract_chpi_locs_kit` | TypeError: raw must be an instance of RawKIT, got <class 'mne.io.fiff.raw.Raw'> instead. (check.py:703 _validate_type <- chpi.py:277 extract_chpi_locs_kit <- <decorator-gen-542>:12 extract_chpi_locs_kit) |
| `f_oneway` | TypeError: reduce() of empty iterable with no initial value (parametric.py:172 f_oneway <- run_function_node_audit.py:273 run <- run_function_node_audit.py:202 audit) |
| `ica_find_ecg_events` | OutputMismatch: Expected 3 values for ['ecg_events', 'ch_ECG', 'average_pulse'], got ndarray (run_function_node_audit.py:277 run <- run_function_node_audit.py:202 audit) |
| `plot_epochs_psd_topomap` | TypeError: Got unexpected keyword argument names for PSD method "multitaper". (check.py:1354 _check_method_kwargs <- spectrum.py:323 __init__ <- spectrum.py:1468 __init__) |

## Not executed, test data could not be computed

| Node | Reason |
| --- | --- |
| `SSD.apply` | SSD.fit: AttributeError: 'SSD' object has no attribute 'R_func' (base.py:230 fit <- ssd.py:268 fit <- run_function_node_audit.py:273 run) |
| `SSD.get_spectral_ratio` | SSD.fit: AttributeError: 'SSD' object has no attribute 'R_func' (base.py:230 fit <- ssd.py:268 fit <- run_function_node_audit.py:273 run) |
| `SSD.inverse_transform` | SSD.fit: AttributeError: 'SSD' object has no attribute 'R_func' (base.py:230 fit <- ssd.py:268 fit <- run_function_node_audit.py:273 run) |
| `SSD.transform` | SSD.fit: AttributeError: 'SSD' object has no attribute 'R_func' (base.py:230 fit <- ssd.py:268 fit <- run_function_node_audit.py:273 run) |
| `XdawnTransformer.inverse_transform` | XdawnTransformer.fit: AttributeError: 'XdawnTransformer' object has no attribute 'R_func' (base.py:245 fit <- xdawn.py:192 fit <- run_function_node_audit.py:273 run) |
| `XdawnTransformer.transform` | XdawnTransformer.fit: AttributeError: 'XdawnTransformer' object has no attribute 'R_func' (base.py:245 fit <- xdawn.py:192 fit <- run_function_node_audit.py:273 run) |

## Not executed

| Node | Reason |
| --- | --- |
| `data_path` | Downloads the EyeLink dataset. |
| `fetch_aparc_sub_parcellation` | Downloads a parcellation. |
| `fetch_data` | Downloads the temazepam sleep dataset. |
| `fetch_dataset` | Downloads any dataset. |
| `fetch_file` | Downloads a file of the ERP CORE dataset. |
| `fetch_hcp_mmp_parcellation` | Downloads a parcellation. |
| `fetch_infant_template` | Downloads infant templates. |
| `fetch_phantom` | Downloads a phantom dataset. |
| `load_data` | Downloads the LIMO dataset. |

## Timed out

| Node | Reason |
| --- | --- |
| `compute_fine_calibration` | No result after 120 s. Magnetometer normal adjustment (in order) ... Fit mismatch 20.95→13.58% Data segment unusable (max angle 18.16 >= 5.0°, 101 residuals > 5.0% (max: 63.57% @ MEG 2421)) Processing interval 2.000 - 3.000 s Magnetometer normal adjustment (worst first) ... Magnetometer normal adjustment (in order) ... Fit mismatch 23.20→14.18% Data segment unusable (max angle 19.27 >= 5.0°, 10... |

## Selected but not generated

These API objects of the placeholders cannot be nodes.

| Object | Reason |
| --- | --- |
| `mne.time_frequency:EpochsTFR.iter_evoked` | EpochsTFR.iter_evoked is not a supported synchronous function or class; use a wrapper function. |
| `mne.time_frequency:EpochsTFRArray.iter_evoked` | EpochsTFRArray.iter_evoked is not a supported synchronous function or class; use a wrapper function. |
| `mne:Epochs.iter_evoked` | Epochs.iter_evoked is not a supported synchronous function or class; use a wrapper function. |
| `mne:Info.from_json_dict` | Static and class methods require a wrapper function. |
| `mne:MixedSourceEstimate.bin` | Unsupported default for MixedSourceEstimate.bin.func; use a wrapper function. |
| `mne:MixedVectorSourceEstimate.bin` | Unsupported default for MixedVectorSourceEstimate.bin.func; use a wrapper function. |
| `mne:SourceEstimate.bin` | Unsupported default for SourceEstimate.bin.func; use a wrapper function. |
| `mne:VectorSourceEstimate.bin` | Unsupported default for VectorSourceEstimate.bin.func; use a wrapper function. |
| `mne:VolSourceEstimate.bin` | Unsupported default for VolSourceEstimate.bin.func; use a wrapper function. |
| `mne:VolVectorSourceEstimate.bin` | Unsupported default for VolVectorSourceEstimate.bin.func; use a wrapper function. |

## Parameter types without a widget

These documented types are not recognized; their parameters use a generic widget.

| Type | Parameters |
| --- | --- |
| `scalar` | tmin, tstart, tstep, tstop, width |
| `iterable` | ch_names, cv, selection, stc |
| `list of Label` | annot, idx, label, labels |
| `float in [0` | alpha, l1_ratio, opacity, smooth |
| `list of Evoked` | all_evoked, all_inst, evoked, evokeds |
| `list of Epochs` | epochs, epochs_list, inst |
| `mne.io.Raw` | inst, raw, raw_event |
| `1]` | alpha, l1_ratio, opacity |
| `float between ``0`` and ``1` | n_eeg, n_grad, n_mag |
| `mne.Evoked` | ecg_evoked, eog_evoked, inst |
| `matplotlib.colors.Colormap` | cmap, colormap |
| `list of Axes` | ax, axes |
| `instance of ~numpy.random.RandomState` | random_state, seed |
| `list of SpatialImage` | flash30, flash5 |
| `)` | buffer, conductivity |
| `matplotlib` | ax, axes |
| `list-like` | factor_levels, times |
| `np.inf` | dgap_freq, fmax |
| `(colormap` | cmap, mask_cmap |
| `bool)` | cmap, mask_cmap |
| `matplotlib colormap` | cmap, mask_cmap |
| `list of ndarray` | labels, pos |
| `mne.Epochs` | epochs, inst |
| `path-line` | ecg_evoked, eog_evoked |
| `instance of (Vol` | stc_est, stc_true |
| `Mixed)SourceEstimate` | stc_est, stc_true |
| `list of AverageTFR` | all_tfr, tfr |
| `matplotlib-style color` | color, colors |
| `list of Projection` | projs |
| `sklearn.model_selection object` | cv |
| `mne.Info` | info |
| `matplotlib.colors.Normalize` | cnorm |
| `dict of float` | std |
| `cross-validation object` | cv |
| `cross-validation generator` | cv |
| `(n_samples` | y |
| `n_targets)` | y |
| `['r2'` | scoring |
| `'corrcoef']` | scoring |
| `{'average_power'` | transform_into |
| `'csp_space'}` | transform_into |
| `‘info’` | rank |
| `‘full’` | rank |
| `Raw object` | raw |
| `list[dict[str` | extras |
| `None]` | extras |
| `mne.Annotations` | annotations |
| `instance of ~numpy.random.Generator` | rng |
| `~numpy.random.RandomState` | rng |
| `Evoked instance` | evoked |
| `list of Evoked instances` | evoked |
| `list of Forward` | fwds |
| `(1` | conductivity |
| `list of Dipole` | dipole |
| `Evoked object` | evoked |
| `Epochs object` | epochs |
| `int (or None)` | buffer_size |
| `EpochsTFR object` | epochs_tfr |
| `list of matplotlib Axes` | ax |
| `list of instances of Dipole` | dipoles |
| `list of instances of Evoked` | evoked |
| `(float` | window |
| `float)` | window |
| `100)` | alpha |
| `list of (n_epochs) list (of n_channels)` | epoch_colors |
| `class` | figure_class |
| `dict of list of Axes` | axes |
| `list[str]` | exclude |
| `Literal["bads"]` | exclude |
| `numpy.dtype` | dtype |
| `{'power'` | estimate |
| `'amplitude'}` | estimate |
| `sequence of {"his_id"` | keep_his |
| `"hand"}` | keep_his |
| `mne.viz.Brain` | fig |
| `list of matplotlib.axes.Axes` | axes |
| `iterable of pair` | other |
| `file-like` | fname |
| `2D array` | events |
| `Raw instance` | raws |
| `iterable of str` | ignore |
| `list of Raw` | raw |
| `list of mne.preprocessing.ICA` | icas |
| `{'mag'` | ch_type |
| `'eeg'}` | ch_type |
| `mne.io.BaseRaw` | inst |
| `mne.BaseEpochs` | inst |
| `array of Axes` | axes |
| `nibabel.spatialimages.SpatialImage` | base_image |
| `1d array` | x0 |
| `{-1` | extrema |
| `1}` | extrema |
| `iterable of mne.Projection` | projs |
| `pathlib.Path` | code |
| `matplotlib.figure.Figure` | fig |
| `array-like of matplotlib.figure.Figure` | fig |
| `array-like of Figure3D` | fig |
| `1D array` | times |
| `SourceEstimate object` | stc |
| `Covariance object` | cov |
| `(n_events` | waveform |
| `n_times)` | waveform |
| `list (or generator) of SourceEstimate` | stcs |
| `(` | colors |
| `4)` | colors |
| `int >= 2` | parts |
| `{'pos'` | mode |
| `'abs'}` | mode |
| `{'lh'` | hemi |
| `None}` | hemi |
| `list with instances of mne.Label` | labels |
| `list of mne.Label` | labels |
| `mne.SourceSpaces` | src |
| `iterable of SourceEstimate` | inst |
| `dict-like` | covariates |
| `scipy.sparse.spmatrix` | adjacency |
| `bool array` | exclude |
| `-1` | tail |
| `0` | tail |
| `1` | tail |
| `dict of tuple` | timefreqs |
| `list of Spectrum` | all_spectrum |
| `2` | norm |
| `float ``≥ 2.0` | time_bandwidth |
| `list of Figure` | figure |
| `1)` | smooth |
| `matplotlib-style color code` | color |
| `matplotlib.backend_bases.Event` | event |
| `tuple(int` | background |
| `int)` | background |
| `_Renderer` | renderer |
| `6` | limits |
| `Axes instance` | axes |
| `list of instance of Dipole` | dipoles |
| `(4` | axes |
| `2)` | axes |
| `list of instances of SourceEstimate` | stcs |
| `instance of :class:`~mne.Epochs` | epochs |
| `{'pyvistaqt'` | backend_name |
| `'jupyterlite_notebook'}` | backend_name |
| `{'qt'` | backend_name |
| `'matplotlib'}` | backend_name |
| `iterator of dict` | pts |
| `list of RawTFR` | tfr |
| `list of EpochsTFR` | tfr |

## Port aliases

Port names that accept the data of a class, derived from the API.

<details><summary>Aliases</summary>

| Port | Aliases |
| --- | --- |
| `acqparserfif` |  |
| `affinemap` | pre_affine |
| `annotations` |  |
| `averagetfr` | all_inst, all_tfr, tfr |
| `averagetfrarray` |  |
| `axes` | ax |
| `axes3d` | axes |
| `baseestimator` | estimator |
| `basetfr` |  |
| `beamformer` | filters |
| `bihemilabel` | label, labels |
| `brain` | fig |
| `calibration` |  |
| `clickableimage` |  |
| `colormap` | cmap |
| `colormaprange` |  |
| `conductormodel` | bem, sphere |
| `contours` |  |
| `coregistration` |  |
| `covariance` | cov, data_cov, inst, noise_cov, orig, signal_cov |
| `crossspectraldensity` | csd, noise_csd |
| `csp` |  |
| `dataframe` | metadata |
| `diffeomorphicmap` | sdr_morph |
| `digmontage` | montage |
| `dipole` | dipoles |
| `dipolefixed` |  |
| `ems` |  |
| `eogregression` | model |
| `epochs` | epochs_list, evoked, inst |
| `epochsspectrum` |  |
| `epochsspectrumarray` |  |
| `epochstfr` | epochs_tfr, tfr |
| `epochstfrarray` |  |
| `evoked` | all_evoked, all_inst, epochs, evokeds, inst |
| `evokedfield` |  |
| `false` | adjacency |
| `figure` | fig |
| `figure3d` | fig, figure |
| `figureclosing` |  |
| `filterestimator` |  |
| `forward` | fwd, fwds, src |
| `generalizingestimator` |  |
| `generator` | rng |
| `gradientremover` |  |
| `hedannotations` |  |
| `ica` | icas |
| `info` | info_from, info_to, montage, pos |
| `inverseoperator` | inv, inverse_operator, src |
| `label` | idx, labels, lh, rh |
| `layeredmesh` |  |
| `layout` |  |
| `linearmodel` |  |
| `mixedsourceestimate` |  |
| `mixedvectorsourceestimate` | stc |
| `nifti1image` | flash5_img |
| `normalize` | cnorm |
| `playbackspeed` |  |
| `projection` | projs |
| `psdestimator` |  |
| `randomstate` | random_state, rng, seed |
| `raw` | evoked, inst, other, raw_er, raw_event |
| `rawkit` | raw |
| `rawtfr` | tfr |
| `rawtfrarray` |  |
| `receptivefield` |  |
| `report` |  |
| `scaler` |  |
| `slidingestimator` |  |
| `sourceestimate` | inst, src, stc, stcs, weights |
| `sourcemorph` | src |
| `sourcesimulator` | stc |
| `sourcespaces` | src, src_from, src_to, vertices |
| `spatialfilter` |  |
| `spatialimage` | base_image, bg_img, flash30, flash5, moving, static |
| `spectrum` | all_inst, all_spectrum |
| `spectrumarray` |  |
| `spoc` |  |
| `ssd` |  |
| `temporalfilter` |  |
| `timechange` |  |
| `timedelayingridge` |  |
| `timefrequency` |  |
| `transform` | destination, mri_head_t, trans |
| `true` | flash5 |
| `uievent` | event |
| `unsupervisedspatialfilter` |  |
| `untar` | processor |
| `unzip` | processor |
| `vectorizer` |  |
| `vectorsourceestimate` | stc |
| `vertexselect` |  |
| `volsourceestimate` |  |
| `volvectorsourceestimate` |  |
| `xdawn` |  |
| `xdawntransformer` |  |

</details>
