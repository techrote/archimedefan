import{MeshViewer}from"./viewer.js";
import{plot,number,download,COLORS}from"./plots.js";
const $=s=>document.querySelector(s);
const node=(tag,cls="",text="")=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text)n.textContent=text;return n;};
const human=s=>s.replace(/_/g," ").replace(/\bmm\b/g,"[mm]").replace(/\bm3 s\b/g,"[m³/s]").replace(/\bkg m3\b/g,"[kg/m³]").replace(/\bpa\b/g,"[Pa]").replace(/\bdeg\b/g,"[°]").replace(/\brpm\b/g,"RPM").replace(/^./,c=>c.toUpperCase());
const clone=x=>JSON.parse(JSON.stringify(x));
const state={boot:null,forms:{},results:{},sections:{},active:"geometry",viewer:null,busy:new Set(),geometryName:"banded"};
const tabs=[
 ["geometry","Geometry","EDITABLE COMPARATIVE MODELS","A band, a blade system, a fair comparison.","Geometry only",""],
 ["aerodynamics","Fan comparisons","UNCALIBRATED BLADE-ELEMENT SCENARIOS","Compare assumptions before comparing designs.","Exploratory model","These curves use assumed section polars and losses. They are not measured fan performance or resolved rotor CFD. Unsupported regions remain visible in the data."],
 ["gap","Ring–housing flow","VERIFIED LAMINAR BASE FLOW","The outer gap remains a flow path.","Finite volume + exact solution","Concentric, fully developed circular Couette and annular Poiseuille flow. A converged base-flow solution can be physically inappropriate when entrance effects, instability or turbulence matter."],
 ["structure","Structural screening","IDEAL ANNULUS · ISOTROPIC ELASTICITY","Loads and sensitivity, without a safety verdict.","No rotor qualification","The free annulus has no blade roots, motor attachment, print anisotropy, defects, fatigue or creep. Material values are assumptions. No allowable speed or strength margin is calculated."],
 ["measurements","Measurements","CALIBRATION · REPEATS · SHARED UNCERTAINTY","Traceable observations and comparisons.","No data loaded","Import observations with units and provenance, or exercise the reduction with labelled synthetic data. An uncertainty budget requires actual calibration evidence."],
 ["evidence","Evidence & methods","CLAIMS, LIMITS AND PRIMARY SOURCES","What does the evidence support?","Research record",""]
];
const primary={
 geometry:["outer_diameter_mm","axial_length_mm","hub_diameter_mm","band_thickness_mm","blade_count","blade_thickness_mm","twist_deg","sweep_deg","splitter_count_per_passage","splitter_span_fraction","banded","housing_clearance_mm"],
 aerodynamics:["rpm","density_kg_m3","dynamic_viscosity_pa_s","radial_stations"],
 gap:["inner_radius_m","outer_radius_m","length_m","delta_pressure_pa","rpm","outer_rpm","cells"],
 structure:["inner_radius_m","outer_radius_m","axial_length_m","density_kg_m3","young_modulus_pa","poisson_ratio","rpm","constraint","elements"],
 measurements:["flow_method","air_density_kg_m3","coverage_factor","calibration_basis","flow_calibration_reference","repeat_basis"]
};
const choices={reference_mode:["equal_blades","equal_envelope","equal_clearance"],constraint:["plane_stress","plane_strain"],flow_method:["calibrated_volume","orifice"]};
function button(text,action,cls=""){const b=node("button",cls,text);b.type="button";b.addEventListener("click",action);return b;}
function heading(parent,text){parent.append(node("h3","",text));}
function notice(parent,items){const list=node("ul","notice-list");for(const item of items||[])list.append(node("li","",typeof item==="string"?item:JSON.stringify(item)));parent.append(list);}
function card(parent,title){const c=node("div","card");if(title)heading(c,title);parent.append(c);return c;}
function metric(parent,value,label,unit=""){const c=node("div","metric"),v=node("strong","",typeof value==="string"?value:number(value));if(unit)v.append(node("em","",unit));c.append(v,node("span","",label));parent.append(c);}
function table(parent,headers,rows){const wrap=node("div","table-wrap"),t=node("table"),head=node("thead"),tr=node("tr");headers.forEach(h=>tr.append(node("th","",h)));head.append(tr);t.append(head);const body=node("tbody");rows.forEach(row=>{const r=node("tr");row.forEach(v=>r.append(node("td",typeof v==="number"?"number":"",v===null||v===undefined?"—":typeof v==="number"?number(v):String(v))));body.append(r);});t.append(body);wrap.append(t);parent.append(wrap);}
function details(parent,value,title="Complete calculation record"){const d=node("details"),s=node("summary","",title);d.append(s);d.addEventListener("toggle",()=>{if(d.open&&!d.querySelector("pre"))d.append(node("pre","",JSON.stringify(value,null,2)));});parent.append(d);}
function form(kind,defaults,aside){
 const main=node("div","form-grid"),advanced=node("div","form-grid"),d=node("details"),s=node("summary","",kind==="geometry"?"Advanced geometry & screening inputs":"Advanced assumptions & calibration");
 d.append(s,advanced);aside.append(main,d);const inputs={};
 for(const[key,value]of Object.entries(defaults)){
  const field=node("div","field"),label=node("label","",human(key)),id="input-"+kind+"-"+key;label.htmlFor=id;let input;
  if(typeof value==="boolean"){input=node("input");input.type="checkbox";input.checked=value;}
  else if(choices[key]){input=node("select");choices[key].forEach(x=>{const opt=node("option","",human(x));opt.value=x;input.append(opt);});input.value=value;}
  else if(typeof value==="object"){input=node("textarea");input.rows=8;input.value=JSON.stringify(value,null,2);field.classList.add("wide");}
  else{input=node("input");input.type=typeof value==="number"?"number":"text";input.value=value;input.step=Number.isInteger(value)&&/(count|cells|elements|stations)/.test(key)?"1":"any";if(typeof value==="string")field.classList.add("wide");}
  input.id=id;input.dataset.field=key;input.addEventListener("input",()=>{setStatus(kind,"Inputs changed. Run the calculation to update the result.");});
  field.append(label,input);(primary[kind]?.includes(key)?main:advanced).append(field);inputs[key]={input,type:typeof value};
 }
 if(!advanced.children.length)d.hidden=true;
 const api={read(){const output={};for(const[key,{input,type}]of Object.entries(inputs)){
  let value;if(type==="boolean")value=input.checked;else if(type==="number"){if(!input.value.trim())throw Error(human(key)+" is required");value=Number(input.value);if(!Number.isFinite(value))throw Error(human(key)+" must be finite");}
  else if(type==="object"){try{value=JSON.parse(input.value);}catch{throw Error(human(key)+" must be valid JSON");}}
  else value=input.value;output[key]=value;}return output;},
  write(values){for(const[key,value]of Object.entries(values)){if(!inputs[key])continue;const{input,type}=inputs[key];if(type==="boolean")input.checked=value;else input.value=type==="object"?JSON.stringify(value,null,2):value;}},
  inputs
 };state.forms[kind]=api;return api;
}
function setStatus(kind,text,bad=false){const section=state.sections[kind];if(!section)return;section.status.textContent=text;section.status.classList.toggle("bad",bad);}
async function request(path,payload){const control=new AbortController(),timer=setTimeout(()=>control.abort(),90000);try{const r=await fetch("/api/"+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload),signal:control.signal});const data=await r.json();if(!r.ok)throw Error(data.error||"Calculation failed");return data;}finally{clearTimeout(timer);}}
function makeSections(){
 for(const[id,title,eyebrow,sub,badge,intro]of tabs){
  const b=button(title,()=>activate(id));b.id="tab-"+id;b.setAttribute("role","tab");b.setAttribute("aria-controls","panel-"+id);b.setAttribute("aria-selected",id==="geometry"?"true":"false");$("#tabs").append(b);
  const section=node("section","panel");section.id="panel-"+id;section.setAttribute("role","tabpanel");section.setAttribute("aria-labelledby",b.id);section.hidden=id!=="geometry";
  const h=node("div","section-heading"),group=node("div");group.append(node("p","eyebrow",eyebrow),node("h2","",sub));const tag=node("span","badge"+(["aerodynamics","structure","measurements"].includes(id)?" amber":""),badge);h.append(group,tag);section.append(h);if(intro)section.append(node("p","intro",intro));
  const layout=node("div","layout"),aside=node("aside","card controls"),content=node("div","content"),status=node("div","status");status.id=id+"-status";status.setAttribute("role","status");
  if(id!=="evidence"){layout.append(aside,content);section.append(layout);}else section.append(content);
  state.sections[id]={section,aside,content,status,tag,tab:b};$("#panels").append(section);
 }
 $("#tabs").addEventListener("keydown",e=>{if(!["ArrowLeft","ArrowRight","Home","End"].includes(e.key))return;e.preventDefault();let i=tabs.findIndex(t=>t[0]===state.active);i=e.key==="Home"?0:e.key==="End"?tabs.length-1:(i+(e.key==="ArrowRight"?1:-1)+tabs.length)%tabs.length;activate(tabs[i][0]);state.sections[tabs[i][0]].tab.focus();});
}
function activate(id){state.active=id;for(const[key,s]of Object.entries(state.sections)){s.section.hidden=key!==id;s.tab.classList.toggle("active",key===id);s.tab.setAttribute("aria-selected",key===id?"true":"false");s.tab.tabIndex=key===id?0:-1;}if(id==="geometry")state.viewer?.draw();if(["gap","structure","aerodynamics"].includes(id)&&!state.results[id])run(id);}
function setupGeometry(){
 const s=state.sections.geometry,label=node("label","","Comparison geometry"),select=node("select");select.id="geometry-preset";label.htmlFor=select.id;
 for(const name of Object.keys(state.boot.geometry_presets)){const opt=node("option","",human(name));opt.value=name;select.append(opt);}s.aside.append(label,select,node("p","small","Only the approximate 160 mm diameter and 60 mm depth originate in the prototype notes."));
 form("geometry",state.boot.geometry,s.aside);
 select.addEventListener("change",()=>{state.geometryName=select.value;state.forms.geometry.write(state.boot.geometry_presets[select.value]);run("geometry");});
 const inputs=state.forms.geometry.inputs;
 inputs.splitter_span_fraction.input.addEventListener("change",()=>{const v=Number(inputs.splitter_span_fraction.input.value);if(v>0&&Number(inputs.splitter_count_per_passage.input.value)===0)inputs.splitter_count_per_passage.input.value=1;if(v===0)inputs.splitter_count_per_passage.input.value=0;});
 inputs.splitter_count_per_passage.input.addEventListener("change",()=>{const v=Number(inputs.splitter_count_per_passage.input.value);if(v===0)inputs.splitter_span_fraction.input.value=0;else if(Number(inputs.splitter_span_fraction.input.value)===0)inputs.splitter_span_fraction.input.value=.2;});
 s.run=button("Update geometry",()=>run("geometry"),"primary");s.aside.append(s.run,s.status);
 const viewport=node("div","card viewport"),top=node("div","view-top"),bottom=node("div","view-bottom"),canvas=node("canvas");
 canvas.id="geometry-view";canvas.tabIndex=0;canvas.setAttribute("aria-label","3D geometry. Drag to orbit, scroll to zoom; arrow keys rotate.");
 top.append(node("span","","Banded and free-tip comparison geometries"));s.meshCount=node("span");top.append(s.meshCount);
 const actions=node("div","actions");actions.append(button("Axial",()=>state.viewer.view("axial")),button("Side",()=>state.viewer.view("side")),button("Isometric",()=>state.viewer.view("iso")));
 const check=node("input");check.type="checkbox";check.checked=true;const cLabel=node("label");cLabel.append(check,document.createTextNode("Housing outline"));check.addEventListener("change",()=>{state.viewer.housing=check.checked;state.viewer.draw();});actions.append(cLabel);bottom.append(node("span","","Drag to orbit · scroll to zoom"),actions);viewport.append(top,canvas,bottom);s.content.append(viewport);state.viewer=new MeshViewer(canvas);if(state.viewer.error)viewport.append(node("p","error",state.viewer.error));
 s.metrics=node("div","metric-grid");s.content.append(s.metrics);s.validation=card(s.content,"Geometry checks");
 const exports=card(s.content,"Editable exports");exports.append(node("p","small","OpenSCAD defines a Boolean union. OBJ and preview STL contain separate closed, overlapping components. They are visualization exports, not qualified manufacturing files."));
 const exActions=node("div","actions");for(const[k,text]of[["json","Parameters JSON"],["scad","Editable OpenSCAD"],["obj","Preview OBJ"],["stl","Preview STL"]])exActions.append(button(text,()=>exportGeometry(k)));exports.append(exActions);
 const importer=node("input");importer.type="file";importer.accept=".json,application/json";importer.id="geometry-import";const l=node("label","","Import parameters");l.htmlFor=importer.id;exports.append(l,importer);importer.addEventListener("change",async()=>{try{if(!importer.files[0])return;const data=JSON.parse(await importer.files[0].text());const config=data.config||data;const unknown=Object.keys(config).filter(k=>!(k in inputs));if(unknown.length)throw Error("Unknown parameter(s): "+unknown.join(", "));state.forms.geometry.write({...state.boot.geometry,...config});await run("geometry");}catch(e){setStatus("geometry",e.message,true);}finally{importer.value="";}});
 s.matching=card(s.section,"What is matched?");s.matching.classList.add("full-card");
}
function setupModel(kind){
 const s=state.sections[kind];
 if(kind==="gap"||kind==="structure"){s.aside.append(button(kind==="gap"?"Use current ring & housing dimensions":"Use current band dimensions",()=>syncDimensions(kind)));}
 form(kind,state.boot[kind],s.aside);
 s.run=button(kind==="gap"?"Solve & refine grid":kind==="structure"?"Solve elastic annulus":"Compare current geometry family",()=>run(kind),"primary");s.aside.append(s.run,s.status);
 if(kind==="aerodynamics")s.aside.append(node("p","small","Geometry comes from the Geometry tab. Section-polar and loss values are arbitrary scenarios until calibrated."));
 s.metrics=node("div","metric-grid");s.content.append(s.metrics);s.plot1=card(s.content);s.plot2=card(s.content);s.summary=card(s.content,"Model scope & calculation record");s.content.append(button("Download calculation JSON",()=>saveResult(kind)));
}
function setupMeasurements(){
 const s=state.sections.measurements,actions=node("div","actions"),importer=node("input");importer.type="file";importer.accept=".csv,text/csv";importer.id="measurement-import";const label=node("label","","Import CSV");label.htmlFor=importer.id;
 actions.append(button("Load synthetic example",()=>{s.csv.value=state.boot.synthetic_csv;s.tag.textContent="Synthetic example";run("measurements");}));s.aside.append(actions,label,importer);form("measurements",state.boot.measurements,s.aside);s.run=button("Reduce current dataset",()=>run("measurements"),"primary");s.aside.append(s.run,s.status);
 const input=card(s.content,"Input CSV");s.csv=node("textarea");s.csv.id="measurement-csv";s.csv.rows=10;s.csv.spellcheck=false;s.csv.placeholder="Load the synthetic example or import observations.";s.csv.setAttribute("aria-label","Measurement CSV data");input.append(s.csv,node("p","small",state.boot.measurement_schema.row_definition));details(input,state.boot.measurement_schema,"CSV schema & units");
 importer.addEventListener("change",async()=>{try{if(!importer.files[0])return;if(importer.files[0].size>1000000)throw Error("CSV exceeds the one-million-character interactive bound");s.csv.value=await importer.files[0].text();await run("measurements");}catch(e){setStatus("measurements",e.message,true);}finally{importer.value="";}});
 s.metrics=node("div","metric-grid");s.content.append(s.metrics);s.summary=card(s.content,"Reduced observations");s.comparison=card(s.content,"Matched group comparison");s.comparison.append(node("p","small","After reduction, choose groups with the same restriction and matched RPM. Shared calibration covariance is retained."));const ca=node("div","actions");s.reference=node("select");s.reference.setAttribute("aria-label","Reference group");s.candidate=node("select");s.candidate.setAttribute("aria-label","Candidate group");ca.append(s.reference,s.candidate,button("Compare groups",()=>run("measurements",{reference_group:Number(s.reference.value),candidate_group:Number(s.candidate.value),matching:{rpm:.01}})));s.comparison.append(ca);s.delta=node("div");s.comparison.append(s.delta);
 const save=node("div","actions");save.append(button("Download reduced JSON",()=>saveResult("measurements")),button("Download input CSV",()=>download("archimedefan-observations.csv",s.csv.value,"text/csv")));s.content.append(save);
}
function setupEvidence(){
 const s=state.sections.evidence,grid=node("div","evidence-grid");for(const c of state.boot.evidence.claims){const item=node("div","card claim");item.append(node("h3","",c.claim),node("span","badge amber",c.status),node("p","",c.reason));const p=node("p"),strong=node("strong","","Next evidence: ");p.append(strong,document.createTextNode(c.next));item.append(p);grid.append(item);}s.content.append(grid);
 const sources=card(s.content,"Primary sources & methods"),list=node("div","source-list");for(const r of state.boot.evidence.sources){const row=node("div","source"),a=node("a","",r.id+" · "+r.title);a.href=r.url;a.target="_blank";a.rel="noopener noreferrer";row.append(a,node("small","",r.kind));list.append(row);}sources.append(list);
 const reproduce=card(s.content,"Reproduce the campaign");reproduce.append(node("p","","Regenerate geometry comparisons, numerical convergence, scenario sensitivities and synthetic data reduction. The output includes source hashes and an artifact manifest."),node("pre","","python -m pip install -r requirements-lock.txt\npython -m pip install --no-deps -e .\npython -m archimedefan campaign --out artifacts/reproduction\npython -m unittest discover -s tests -v"),node("p","small","OpenSCAD, optional STEP and the independent OpenFOAM benchmark have separate qualification records. No full-rotor CFD or physical qualification is implied."));
}
function syncDimensions(kind){try{const c=state.forms.geometry.read();if(!c.banded)throw Error("Select a banded geometry to copy its ring dimensions.");if(kind==="gap")state.forms.gap.write({inner_radius_m:c.outer_diameter_mm/2000,outer_radius_m:(c.outer_diameter_mm/2+c.housing_clearance_mm)/1000,length_m:c.axial_length_mm/1000});else state.forms.structure.write({inner_radius_m:(c.outer_diameter_mm/2-c.band_thickness_mm)/1000,outer_radius_m:c.outer_diameter_mm/2000,axial_length_m:c.axial_length_mm/1000});setStatus(kind,"Dimensions copied. Material and flow assumptions are unchanged; run to update.");}catch(e){setStatus(kind,e.message,true);}}
async function run(kind,comparison=null){
 if(state.busy.has(kind))return;const s=state.sections[kind];state.busy.add(kind);s.run.disabled=true;setStatus(kind,"Calculating…");
 try{
  const payload={config:state.forms[kind].read()};if(kind==="aerodynamics")payload.geometry=state.forms.geometry.read();if(kind==="measurements"){payload.csv=s.csv.value;if(comparison)payload.comparison=comparison;}
  const result=await request(kind,payload);state.results[kind]=result;render(kind,result);setStatus(kind,kind==="geometry"&&!result.validation.valid?"Geometry rejected. Correct the inputs shown below.":"Calculation complete. Inputs and limitations are included in the downloadable record.",kind==="geometry"&&!result.validation.valid);
 }catch(e){setStatus(kind,e.name==="AbortError"?"Calculation timed out. Try a smaller discretization.":e.message,true);}finally{state.busy.delete(kind);s.run.disabled=false;}
}
function render(kind,r){
 const s=state.sections[kind];s.metrics.replaceChildren();
 if(kind==="geometry"){
  s.validation.replaceChildren();heading(s.validation,r.validation.valid?"Geometric checks passed":"Geometry is invalid");notice(s.validation,r.validation.errors);notice(s.validation,r.validation.warnings);details(s.validation,r.validation.checks,"Dimensional checks");
  if(!r.mesh){s.meshCount.textContent="Previous valid mesh retained";return;}
  state.viewer.setMesh(r.mesh);s.meshCount.textContent=r.mesh.vertices.length.toLocaleString()+" vertices · "+r.mesh.faces.length.toLocaleString()+" triangles";
  const m=r.metrics;metric(s.metrics,m.open_section_area_m2*1e4,"Open axial section","cm²");metric(s.metrics,m.section_blockage_fraction*100,"Geometric section blockage","%");metric(s.metrics,m.rotor_volume_m3*1e6,"Union volume estimate","cm³");metric(s.metrics,m.min_normal_thickness_m*1000,"Minimum local normal thickness","mm");
  details(s.validation,m,"Full geometry metrics");s.matching.replaceChildren();heading(s.matching,"What is matched?");table(s.matching,["Model","Blade radius [mm]","Swept area [cm²]","Free-tip gap [mm]","Band gap [mm]","Changed boundary"],Object.entries(r.matching).map(([name,c])=>[human(name),c.blade_tip_radius_mm,c.swept_area_m2*1e4,c.free_tip_gap_mm,c.band_housing_gap_mm,c.changed]));
 }else if(kind==="aerodynamics"){
  const curves=Object.entries(r.curves),all=curves.flatMap(([,c])=>c.rows),valid=all.filter(p=>p.supported);
  metric(s.metrics,curves.length,"Matched geometry scenarios");metric(s.metrics,valid.length+" / "+all.length,"Points inside declared model domain");metric(s.metrics,curves[0]?.[1].config.rpm,"Hypothetical speed","RPM");metric(s.metrics,valid.length?Math.max(...valid.map(p=>Math.abs(p.energy_balance_relative||0))):null,"Maximum relative energy imbalance");
  const series=(key)=>curves.map(([name,c])=>({name:human(name),points:c.rows.map(p=>[p.flow_m3_s*1000,p.supported?p[key]:null])}));
  plot(s.plot1,{record:r,title:"Static pressure scenarios",xLabel:"Useful volume flow [L/s]",yLabel:"Static pressure rise [Pa]",series:series("pressure_pa"),zeroY:true,note:"Missing regions are outside the model domain. No measured curve or physical ranking is established."});
  plot(s.plot2,{record:r,title:"Shaft-power scenarios",xLabel:"Useful volume flow [L/s]",yLabel:"Calculated shaft power [W]",series:series("shaft_power_w"),zeroY:true});
  s.summary.replaceChildren();heading(s.summary,"Comparison constraints & validity");s.summary.append(node("p","split-note","All section-polar and loss coefficients are uncalibrated. A supported numerical point is not a validated physical point."));
  table(s.summary,["Geometry","Supported / sampled","Domain exclusions"],curves.map(([name,c])=>[human(name),c.supported_points+" / "+c.rows.length,[...new Set(c.rows.filter(p=>!p.supported).map(p=>p.reason||p.status))].join("; ")]));details(s.summary,r.geometry_matching,"Exact geometry matching contract");details(s.summary,r);
 }else if(kind==="gap"){
  metric(s.metrics,r.flow_m3_s*1000,"Laminar axial flow","L/s");metric(s.metrics,r.inner_rotation_power_w,"Inner-wall rotational power","W");metric(s.metrics,r.verification.flow_relative_error*100,"Flow error vs exact solution","%");metric(s.metrics,r.axial_reynolds_hydraulic_diameter,"Axial Reynolds number");
  const p=r.profiles,x=p.radius_m.map(v=>v*1000);
  plot(s.plot1,{record:r,title:"Annular velocity profiles",xLabel:"Radius [mm]",yLabel:"Velocity [m/s]",series:[{name:"Axial FV",points:x.map((v,i)=>[v,p.axial_velocity_m_s[i]])},{name:"Axial exact",points:x.map((v,i)=>[v,p.axial_exact_m_s[i]]),dashed:true},{name:"Tangential FV",points:x.map((v,i)=>[v,p.azimuthal_velocity_m_s[i]])},{name:"Tangential exact",points:x.map((v,i)=>[v,p.azimuthal_exact_m_s[i]]),dashed:true}]});
  const rows=r.convergence.rows;plot(s.plot2,{record:r,title:"Discretization convergence",xLabel:"Radial cells",yLabel:"Relative error",logX:true,logY:true,series:[{name:"Axial flow",points:rows.map(p=>[p.cells,p.flow_relative_error??p.verification?.flow_relative_error])},{name:"Inner torque",points:rows.map(p=>[p.cells,p.torque_relative_error??p.verification?.torque_relative_error])}]});
  s.summary.replaceChildren();heading(s.summary,"Conservation & model limits");notice(s.summary,r.flags);table(s.summary,["Verification quantity","Value"],Object.entries(r.verification).filter(([,v])=>typeof v==="number"));s.summary.append(node("p","small","Fully developed concentric laminar base flow. End effects, roughness, eccentricity, instability and turbulence are excluded."));details(s.summary,r);
 }else if(kind==="structure"){
  metric(s.metrics,r.peak_hoop_stress_exact_boundary_pa/1e6,"Ideal-annulus peak hoop stress","MPa");metric(s.metrics,r.max_displacement_m*1e6,"Maximum radial displacement","µm");metric(s.metrics,r.rotational_energy_j,"Annulus rotational energy","J");metric(s.metrics,r.mass_kg*1000,"Annulus mass at assumed density","g");
  const x=r.centres_r_m.map(v=>v*1000);plot(s.plot1,{record:r,title:"Ideal-annulus stress field",xLabel:"Radius [mm]",yLabel:"Stress [MPa]",series:[{name:"Hoop FE",points:x.map((v,i)=>[v,r.hoop_stress_pa[i]/1e6])},{name:"Radial FE",points:x.map((v,i)=>[v,r.radial_stress_pa[i]/1e6])},{name:"Hoop exact",points:x.map((v,i)=>[v,r.exact_at_centres.hoop_stress_pa[i]/1e6]),dashed:true}]});
  plot(s.plot2,{record:r,title:"Radial displacement",xLabel:"Radius [mm]",yLabel:"Displacement [µm]",series:[{name:"Finite element",points:r.nodes_r_m.map((v,i)=>[v*1000,r.displacement_m[i]*1e6])},{name:"Closed solution",points:r.nodes_r_m.map((v,i)=>[v*1000,r.exact_at_nodes.displacement_m[i]*1e6]),dashed:true}]});
  s.summary.replaceChildren();heading(s.summary,"Verification and exclusions");notice(s.summary,r.warnings);table(s.summary,["Verification quantity","Value"],Object.entries(r.verification));details(s.summary,r);
 }else if(kind==="measurements"){
  s.tag.textContent=r.data_kind==="synthetic"?"Synthetic example":"User-labelled measured data";metric(s.metrics,r.groups.length,"Specimen / point groups");metric(s.metrics,r.groups.reduce((a,g)=>a+g.repeat_count,0),"Settled repeat rows");metric(s.metrics,r.config.coverage_factor,"Declared coverage factor");metric(s.metrics,r.data_kind,"Data provenance");
  s.summary.replaceChildren();heading(s.summary,r.notice);const val=(g,k)=>g.metrics[k]?.estimate;
  table(s.summary,["Group","Specimen / point","RPM","Flow [L/s]","Pressure [Pa]","Pressure u [Pa]","Electrical [W]","Shaft [W]"],r.groups.map(g=>[g.group_id,g.specimen_id+" / "+g.point_id,val(g,"rpm"),val(g,"volume_flow_m3_s")*1000,val(g,"static_pressure_pa"),g.metrics.static_pressure_pa.combined_standard_uncertainty,val(g,"electrical_power_w"),val(g,"shaft_power_w")]));
  notice(s.summary,r.warnings);for(const g of r.groups)if(g.warnings.length){s.summary.append(node("p","small","Group "+g.group_id));notice(s.summary,g.warnings);}s.summary.append(node("p","small",r.interpretation));details(s.summary,r);
  for(const select of [s.reference,s.candidate]){const previous=select.value;select.replaceChildren();for(const g of r.groups){const o=node("option","",g.group_id+" · "+g.specimen_id+" / "+g.point_id);o.value=g.group_id;select.append(o);}if([...select.options].some(o=>o.value===previous))select.value=previous;}
  if(s.reference.value===s.candidate.value&&r.groups.length>1)s.candidate.value=r.groups[1].group_id;
  s.delta.replaceChildren();if(r.comparison){const c=r.comparison;s.delta.append(node("p","dataset-label",c.comparison_status));if(c.metrics)table(s.delta,["Metric","Candidate − reference","Standard uncertainty","Expanded interval"],Object.entries(c.metrics).map(([k,v])=>[human(k),v.difference_candidate_minus_reference,v.combined_standard_uncertainty,v.expanded_interval?v.expanded_interval.map(x=>number(x)).join(" to "):"Unavailable"]));details(s.delta,c,"Matching and covariance record");}
 }
}
function saveResult(kind){if(!state.results[kind])return;download("archimedefan-"+kind+".json",JSON.stringify(state.results[kind],null,2));}
async function exportGeometry(format){try{const r=await fetch("/api/export",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({format,config:state.forms.geometry.read()})});if(!r.ok)throw Error((await r.json()).error);const name=(r.headers.get("Content-Disposition")||"").match(/filename="([^"]+)"/)?.[1]||"geometry."+format;download(name,await r.blob());setStatus("geometry","Export created from the current parameter values.");}catch(e){setStatus("geometry",e.message,true);}}
async function init(){try{const r=await fetch("/api/bootstrap");const b=await r.json();if(!r.ok)throw Error(b.error);state.boot=b;makeSections();setupGeometry();["aerodynamics","gap","structure"].forEach(setupModel);setupMeasurements();setupEvidence();activate("geometry");$("#connection").textContent="Local models ready · v"+b.version;await run("geometry");}catch(e){$("#connection").textContent="Laboratory could not start";const error=$("#global-error");error.hidden=false;error.textContent=e.message;}}
init();
