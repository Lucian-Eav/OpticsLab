import type { FieldPalette } from '@physicslab/ui';

export interface Knob { key:string; label:string; unit:string; low:number; high:number; step:number; decimals:number; initial:number; choices:string[]; hint:string }
export interface Experiment { key:string; name:string; domain:string; sub_category:string; archived?:boolean; summary:string; theme:string; phenomena:string[]; aliases:string[]; has_camera:boolean; default_view:string; presets:string[]; knobs:Knob[] }
export interface Catalog { domains:string[]; domain_artworks:Record<string,string>; subcategories:Record<string,string[]>; active_count?:number; total_count?:number; archived_experiments?:Experiment[]; experiments:Experiment[] }
export interface Lesson { lead:string; mechanism:string; takeaway:string; formulas:[string,string][]; equation:string; assumption:string }
export interface MeshData { id:number; positions:number[]; normals:number[]; colors:number[]; material:'metal'|'matte'|'mirror'|'glass'; alpha:number; double:boolean }
export interface ScreenData { id:number; vertices:number[][]; data_url:string }
export interface Handle { key:string; anchor:number[]; axis:number[]; value:number }
export interface Bench { meshes:MeshData[]; screens:ScreenData[]; handles:Handle[]; labels:{pos:number[];text:string}[]; shadows:{x:number;y:number;radius:number}[]; beams:{a:number[];b:number[];spread:number;radius:number;color:string;power:number}[]; paths:{points:number[][];width:number;color:string;power:number;flow:boolean}[] }
export interface Panel { name:string; blob:string; shape:number[]; palette:FieldPalette; xlim:[number,number]; ylim:[number,number]; xunit:string; yunit:string; pick_x:string|null; pick_y:string|null }
export interface Header { type:'frame'; seq:number; key:string; revision:number; params:Record<string,number>; readings:[string,string][]; acquisition_status:[string,string]|null; polar_feedback:string; scan_knob:string; ev:number; sensor_noise:boolean; enabled_controls:Record<string,boolean>; panels:Panel[]; trace:{x_blob:string; curves:{name:string;blob:string}[]; title:string; xlabel:string; ylabel:string; marker:number|null; marks:[string,number][]; pick_x:string|null}; camera:{shape:[number,number,number];blob:string;clipped:number}|null; bench3d:Bench; _blobs:Record<string,[number,number]> }
export interface Header {
  next_view?: string | null;
  invalidated?: string[];
  white_scan_ready?: boolean;
  hologram_slots?: number[];
  ring_count?: number;
}
export interface Frame { header:Header; floats:Record<string,Float32Array>; bytes:Record<string,Uint8Array> }

export type Vec2 = [number, number];
export type Vec3 = [number, number, number];
interface OpticalElement { id:string; kind:string; params:Record<string,number> }
export interface SpaceElement extends OpticalElement { position:Vec3; yaw_deg:number; pitch_deg:number; roll_deg:number }
export interface AxisElement extends OpticalElement { z_mm:number }
export interface RayElement { id:string; kind:string; name:string; x:number; y:number; angle:number; size?:number; focal?:number; index?:number; spread?:number; count?:number; thickness?:number }
export interface SpaceScene { format:'opticslab.space'; version:1; length_unit:'mm'; angle_unit:'deg'; elements:SpaceElement[] }
export interface AxisBench { format:'opticslab.axis'; version:1; length_unit:'mm'; elements:AxisElement[] }
export interface RayScene { format:'opticslab.rays'; version:1; unit:'mm'; title:string; extensions:boolean; elements:RayElement[] }
export type WorkbenchKnobSpec = Pick<Knob,'key'|'label'|'unit'|'low'|'high'|'step'|'initial'|'choices'|'decimals'>;
interface OpticalMeta { labels:Record<string,string>; presets:string[]; specs:Record<string,WorkbenchKnobSpec[]> }
export interface WorkbenchesMeta {
  space: OpticalMeta & { shelves:{name:string;kinds:string[]}[]; chapter_presets:{key:string;name:string;presets:string[]}[]; coverage:Record<string,{status:string;preset:string|null;description:string}> };
  axis: OpticalMeta & { z_min_mm:number; z_max_mm:number };
  ray:{ kinds:Record<string,string>; source_kinds:string[]; glass_kinds:string[]; parameters:Record<string,{label:string;minimum:number;maximum:number;step:number;unit:string}>; specific:Record<string,string[]>; tips:Record<string,string>; examples:{key:string;title:string}[] };
  analysis:{key:string;title:string;description:string;file_filter:string;uses_bench:boolean}[];
  assistant:{model_installed:boolean};
}
export interface DetectorData { shape:Vec2; full_shape:Vec2; peak:number; extent_mm:number; wavelength_nm:number; data_f32_b64:string; profile:number[] }
export interface SpaceTrace { camera_id:string|null; width_mm:number; arrivals:number; power:number; message:string; paths_mm:number[]; optical_paths_mm:number[]; diagnostics:string[]; diagnostic_state:'hit'|'back_or_blocked'|'missed'|'unsupported'; diagnostic_hint:string; segments:{start:Vec3;end:Vec3;power:number;start_id:string;hit_id:string|null;medium_index:number}[]; detector:DetectorData|null }
export interface AxisResult { camera_id:string|null; extent_mm:number; transmission:number; message:string; focus:{z_mm:number;magnification:number}|null; detector:DetectorData|null }
export interface RayTrace { emitted:number; truncated:number; tir:number; segments:{start:Vec2;end:Vec2;source:string;event:string;target:string|null}[]; extensions:[Vec2,Vec2][]; screen_hits:Record<string,number[]>; geometries:Record<string,Vec2[]> }
export interface AnalysisResult {key:string; title:string; detail:string; metrics:[string,string][]}
export interface ChatTurn {role:'user'|'assistant';content:string}
export interface CopilotPreset {id:string;label:string;base_url:string;default_model:string;needs_key:boolean}
export interface CopilotConfig {
  provider:string;base_url:string;model:string;temperature:number;has_api_key:boolean;
  api_key_masked:string;local_gguf_installed:boolean;presets:CopilotPreset[];
}
export interface CopilotConfigPatch {provider?:string;base_url?:string;model?:string;temperature?:number;api_key?:string;clear_api_key?:boolean}
export interface CopilotTestResult {ok:boolean;latency_ms:number;provider:string;model:string;message:string}
export interface CopilotContext {
  view:'home'|'experiment'|'space'|'axis'|'ray'|'analysis'|'projects';
  experiment?:{key:string;name:string;domain:string;view:string;params:Record<string,number>;readings:[string,string][]};
  space?:{scene:SpaceScene;selected_id:string;camera_id:string};
  axis?:{name:string;element_count:number};
  analysis?:{tab:string;captured_count:number};
}
export interface CopilotRequest {question:string;history:ChatTurn[];context:CopilotContext}
export interface CopilotToolUsed {name:string;label:string;summary:string}
export type CopilotAction =
  | {type:'open_experiment';key:string;name:string;domain:string;summary:string}
  | {type:'apply_params';experiment_key:string;experiment_name:string;params:Record<string,number>;changes:{key:string;label:string;before:number|null;after:number;unit:string}[];rationale:string}
  | {type:'apply_space_scene';scene:SpaceScene;notes:string[]}
  | {type:'open_analysis';tab:'fit'|'compare'|'materials'|'photonics'|'abcd_zos';label:string};
export interface CopilotResponse {mode:string;provider:string;model:string;reply:string;tools_used:CopilotToolUsed[];actions:CopilotAction[]}
export type CopilotStreamEvent = {type:'status'|'delta';text:string}|{type:'tool';tool:CopilotToolUsed}|({type:'done'} & CopilotResponse)|{type:'error';detail:string};
export interface AssistantAnswer {mode:string;reply:string;proposed_scene:SpaceScene|null;notes:string[]}

export interface CapturedCurve { id:string; label:string; source:string; xlabel:string; ylabel:string; x:number[]; y:number[]; capturedAt:string }
export type CurveDraft=Omit<CapturedCurve,'id'|'capturedAt'>;
export type FitModel='linear'|'gaussian'|'lorentzian'|'voigt'|'exp_decay'|'sine';
export interface FitRequest {x:number[];y:number[];model:FitModel}
export interface FitParam {key:string;label:string;value:number;stderr:number|null;unit:string}
export interface FitResponse {model:FitModel;formula:string;params:FitParam[];derived:[string,string][];r2:number;rmse:number;x:number[];y_fit:number[];residuals:number[]}
export interface CompareCurve {id:string;label:string;x:number[];y:number[]}
export interface CompareMetric {id:string;label:string;x_peak:number;y_max:number;y_min:number;fwhm:number|null;area:number;centroid:number|null}
export interface ComparePair {label_a:string;label_b:string;has_overlap:boolean;x_common:number[];y_a:number[];y_b:number[];diff:number[];rms_diff:number|null;max_abs_diff:number|null;peak_shift:number;peak_ratio:number|null;correlation:number|null}
export interface CompareResponse {metrics:CompareMetric[];pair:ComparePair}
export interface MaterialMeta {key:string;name:string;category:string;range_nm:[number,number];is_metal:boolean;vd:number|null}
export interface MaterialProbe {n:number;ng?:number;gvd_fs2_mm?:number;brewster_deg?:number;critical_deg?:number|null;vd?:number|null;kappa?:number;reflectance?:number;skin_depth_nm?:number}
export interface MaterialEvalRow extends MaterialMeta {n:(number|null)[];ng?:(number|null)[];gvd_fs2_mm?:(number|null)[];kappa?:(number|null)[];reflectance?:(number|null)[];skin_depth_nm?:(number|null)[];probe:MaterialProbe|null}
export interface DoubletPair {f_ref_mm:number;f1_mm:number;f2_mm:number;secondary_spectrum_mm:number}
export interface MaterialsEvalResponse {wavelength_nm:number[];probe_nm:number;materials:MaterialEvalRow[];doublet_pair?:DoubletPair}
export interface MaterialsEvalRequest {keys:string[];w_min_nm:number;w_max_nm:number;probe_nm:number}
export interface CompareRequest {curves:CompareCurve[]}
export interface SpectralResponse {wavelength_nm:number;frequency_thz:number;wavenumber_cm1:number;energy_ev:number;angular_freq_rad_ps:number;bandwidth_ghz:number;pulse_fwhm_fs:number;coherence_length_um:number}
export interface GaussianLinkResponse {rayleigh_mm:number;divergence_mrad:number;peak_irradiance_w_cm2:number;peak_field_v_m:number;airy_diameter_um:number;f_number_paraxial:number;f_number_exact:number}
export interface AttenuationResponse {transmittance_pct?:number;od?:number;loss_db?:number;amplitude_ratio?:number;power_mw?:number;power_dbm?:number}
export type PhotonicsResponse=SpectralResponse|GaussianLinkResponse|AttenuationResponse;
export type PhotonicsRequest = {mode:'spectral';input_kind:'wavelength_nm'|'frequency_thz'|'wavenumber_cm1'|'energy_ev';value:number;bandwidth_nm?:number;pulse_shape?:'gaussian'|'sech2'}|{mode:'gaussian_link';wavelength_nm:number;waist_mm:number;power_mw:number;m2?:number;na?:number}|{mode:'attenuation';input_kind:'transmittance_pct'|'od'|'loss_db'|'power_mw'|'power_dbm';value:number};
export type AbcdElementKind='space'|'thin_lens'|'curved_mirror'|'flat_interface'|'curved_interface'|'dielectric_slab';
export interface AbcdCascadeElement {kind:AbcdElementKind;label?:string;d_mm?:number;f_mm?:number;R_mm?:number;n?:number;n1?:number;n2?:number}
export interface AbcdCascadeRequest {elements:AbcdCascadeElement[];n_in?:number;ray?:{y0_mm:number;theta0_mrad:number};gaussian?:{wavelength_nm:number;w0_mm:number;z0_mm:number}}
export interface AbcdCascadeStep {index:number;label:string;z_mm:number;y_mm:number;theta_mrad:number;w_mm:number;R_mm:number|null;matrix:[[number,number],[number,number]]}
export interface AbcdCascadeResponse {matrix:[[number,number],[number,number]];det:number;efl_mm:number|null;bfl_mm:number|null;ffl_mm:number|null;h1_mm:number|null;h2_mm:number|null;half_trace:number;stable:boolean;steps:AbcdCascadeStep[]}

export interface ObservationNote { id:string; date:string; name:string; text:string; params:Record<string,number> }
export interface ObservationEntry {
  index:number; note:ObservationNote; known:boolean; domain:string; sub_category?:string; archived?:boolean; experiment_name:string;
  formatted_params:{key:string; label:string; display:string}[];
}
export interface ObservationsResponse { path:string; exists:boolean; source:'local'|'uploaded'; entries:ObservationEntry[] }
export interface ProjectSummary {
  version:string; experiment_count:number; archived_count?:number; total_experiment_count?:number; domain_count:number; observations_path:string;
  observations_exists:boolean; fallback_available:boolean;
}
export type InspectedDocument = {format:string; element_count:number; title:string; json_text:string} & (
  {kind:'space'; document:SpaceScene} | {kind:'axis'; document:AxisBench} | {kind:'ray'; document:RayScene}
);
