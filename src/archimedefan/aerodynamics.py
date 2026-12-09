"""Energy-accounted blade-element scenarios; no calibrated rotor prediction.

Polar, tip-loss, splitter-effectiveness, entrance and windage coefficients are
analyst-selected closures. Unsupported incidence/stall states return null
performance quantities. This is not blade-resolved CFD or structural evidence.
"""
from __future__ import annotations
from dataclasses import asdict, dataclass, replace
from functools import lru_cache
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import platform
from typing import Iterable, Mapping
import numpy as np
import scipy
from scipy.optimize import brentq
from .annular_gap import AnnularGapConfig, exact_gap, gap_convergence, solve_annular_gap


DEFAULT_CLOSURE_RANGES = {
    "lift_slope_per_rad": (2.5, 6.0),
    "profile_cd0": (0.025, 0.14),
    "profile_cd2": (0.02, 0.08),
    "tip_loss_coefficient": (0.0, 8.0),
    "gap_entrance_loss_coefficient": (0.5, 5.0),
    "ring_windage_multiplier": (1.0, 20.0),
    "splitter_lift_effectiveness": (0.0, 1.0),
}


@dataclass(frozen=True)
class AeroConfig:
    name: str = "banded_proxy"
    hub_radius_m: float = 0.020
    tip_radius_m: float = 0.078
    ring_outer_radius_m: float = 0.080
    housing_radius_m: float = 0.081
    axial_length_m: float = 0.060
    blade_count: int = 6
    blade_thickness_m: float = 0.0024
    root_flare_m: float = 0.0008
    root_flare_span_m: float = 0.004
    sweep_deg: float = 20.0
    twist_deg: float = 70.0
    cad_twist_sign: int = 1
    banded: bool = True
    splitter_count_per_passage: int = 0
    splitter_span_fraction: float = 0.0
    rpm: float = 1200.0
    density_kg_m3: float = 1.20
    dynamic_viscosity_pa_s: float = 1.81e-5
    lift_slope_per_rad: float = 4.0
    profile_cd0: float = 0.06
    profile_cd2: float = 0.04
    incidence_limit_deg: float = 12.0
    splitter_lift_effectiveness: float = 0.65
    tip_loss_coefficient: float = 3.0
    gap_entrance_loss_coefficient: float = 1.5
    ring_windage_multiplier: float = 3.0
    radial_stations: int = 32


def _thickness(c, r, splitter=False):
    def bump(distance):
        x=max(0.,min(1.,1-max(0.,distance)/c.root_flare_span_m))
        return x*x*(3-2*x)
    return c.blade_thickness_m+c.root_flare_m*(bump(c.tip_radius_m-r)+(0. if splitter else bump(r-c.hub_radius_m)))


def _open_area(c: AeroConfig) -> float:
    span=c.tip_radius_m-c.hub_radius_m
    main=c.blade_thickness_m*span+c.root_flare_m*c.root_flare_span_m
    ss=c.splitter_span_fraction*span
    x=min(ss/c.root_flare_span_m,1.)
    split=c.blade_thickness_m*ss+c.root_flare_m*c.root_flare_span_m*(x-x**3+.5*x**4)
    solid=c.blade_count*(main+c.splitter_count_per_passage*split)
    return math.pi*(c.tip_radius_m**2-c.hub_radius_m**2)-solid


def validate_aero(c: AeroConfig) -> None:
    if not isinstance(c, AeroConfig):
        raise TypeError("config must be AeroConfig")
    if not isinstance(c.name, str) or not c.name or len(c.name) > 120:
        raise ValueError("name must be a nonempty string of at most 120 characters")
    if not isinstance(c.banded, bool):
        raise ValueError("banded must be boolean")
    ints = {"blade_count": (1,100), "splitter_count_per_passage": (0,3), "radial_stations": (8,128), "cad_twist_sign": (-1,1)}
    for key, (lo,hi) in ints.items():
        value = getattr(c,key)
        if isinstance(value,bool) or not isinstance(value,int) or not lo <= value <= hi:
            raise ValueError(f"{key} must be an integer between {lo} and {hi}")
    for key,value in asdict(c).items():
        if key in ints or key in ("name","banded"):
            continue
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or abs(value)>1e12:
            raise ValueError(f"{key} must be finite and within the numerical implementation range")
    for key in ("hub_radius_m","tip_radius_m","ring_outer_radius_m","housing_radius_m","axial_length_m","blade_thickness_m","root_flare_span_m","density_kg_m3","dynamic_viscosity_pa_s"):
        if getattr(c,key) < 1e-12:
            raise ValueError(f"{key} must be at least 1e-12 in this numerical implementation")
    if not c.hub_radius_m < c.tip_radius_m < c.housing_radius_m:
        raise ValueError("require 0 < hub_radius_m < tip_radius_m < housing_radius_m")
    if c.banded and not c.tip_radius_m < c.ring_outer_radius_m < c.housing_radius_m:
        raise ValueError("banded geometry requires blade tip < ring outside < housing")
    if not 1 <= c.twist_deg <= 170:
        raise ValueError("twist_deg must lie between 1 and 170 for this helical proxy")
    if c.cad_twist_sign==0:
        raise ValueError("cad_twist_sign must be -1 or +1")
    if c.rpm < 0:
        raise ValueError("reverse rotation is outside this model")
    if not 0 <= c.splitter_span_fraction <= .8 or (c.splitter_count_per_passage and c.splitter_span_fraction == 0):
        raise ValueError("splitter_span_fraction must be in [0,0.8], and positive for active splitters")
    if c.root_flare_m < 0 or c.root_flare_span_m > (c.tip_radius_m-c.hub_radius_m)/2:
        raise ValueError("nonnegative root collars must not overlap")
    if abs(c.sweep_deg)>80:
        raise ValueError("sweep_deg must lie in [-80,80] for this proxy")
    if c.splitter_count_per_passage and not c.banded:
        raise ValueError("outer-root splitters require the rotating band")
    if not 0 <= c.splitter_lift_effectiveness <= 1:
        raise ValueError("splitter_lift_effectiveness must lie in [0,1]")
    if not 0 < c.lift_slope_per_rad <= 2*math.pi:
        raise ValueError("lift_slope_per_rad must lie in (0,2*pi]")
    if not 0 < c.incidence_limit_deg <= 20:
        raise ValueError("incidence_limit_deg must lie in (0,20]")
    for key in ("profile_cd0","profile_cd2","tip_loss_coefficient","gap_entrance_loss_coefficient","ring_windage_multiplier"):
        if getattr(c,key)<0:
            raise ValueError(f"{key} must be nonnegative")
    if _open_area(c)<=0 or c.blade_count*(c.blade_thickness_m+c.root_flare_m) >= math.tau*c.hub_radius_m:
        raise ValueError("blade circumferential thickness closes the flow passage")
    splitter_root=c.tip_radius_m-c.splitter_span_fraction*(c.tip_radius_m-c.hub_radius_m)
    if c.blade_count*(1+c.splitter_count_per_passage)*(c.blade_thickness_m+c.root_flare_m) >= math.tau*splitter_root:
        raise ValueError("splitter circumferential thickness closes its innermost passage")


def aero_from_geometry(geometry: Mapping | object, *, rpm: float=1200., **overrides) -> AeroConfig:
    """Translate explicit mm geometry. RPM is magnitude in the pumping sense.

    For theta increasing with z, the pumping rotation for +z is negative theta.
    This model uses speed magnitudes and does not infer a motor's wiring.
    """
    from .geometry import GeometryConfig, require_valid, radii_mm
    g=GeometryConfig.from_mapping(geometry) if isinstance(geometry,Mapping) else geometry
    if not isinstance(g,GeometryConfig):
        raise ValueError("Aerodynamic scenarios currently support the helical GeometryConfig family only")
    require_valid(g)
    rr=radii_mm(g)
    if abs(g.twist_deg)<1:
        raise ValueError("Zero/near-zero helical twist has no supported pumping blade-element model")
    data=dict(name="edited_geometry_proxy",hub_radius_m=rr["hub"]/1000,
        tip_radius_m=rr["blade_tip"]/1000,ring_outer_radius_m=rr["band_outer"]/1000,
        housing_radius_m=rr["housing_inner"]/1000,axial_length_m=g.axial_length_mm/1000,
        blade_count=g.blade_count,blade_thickness_m=g.blade_thickness_mm/1000,
        root_flare_m=g.root_flare_mm/1000,root_flare_span_m=g.root_flare_span_mm/1000,
        sweep_deg=g.sweep_deg,twist_deg=abs(g.twist_deg),cad_twist_sign=1 if g.twist_deg>0 else -1,banded=g.banded,
        splitter_count_per_passage=g.splitter_count_per_passage,
        splitter_span_fraction=g.splitter_span_fraction,rpm=rpm)
    data.update(overrides)
    config=AeroConfig(**data)
    validate_aero(config)
    return config


config_from_geometry=aero_from_geometry


def kinematic_convention(c:AeroConfig)->dict:
    """Preserve CAD handedness while the scalar model uses speed magnitudes."""
    return {"rpm_is_speed_magnitude":True,"modeled_delivered_flow_axis":"positive_z",
        "signed_cad_twist_deg":c.cad_twist_sign*c.twist_deg,
        "signed_rotation_rpm_about_positive_z":-c.cad_twist_sign*c.rpm,
        "signed_angular_velocity_rad_s_about_positive_z":-c.cad_twist_sign*c.rpm*math.tau/60,
        "scalar_power_and_gap_closures_use_speed_magnitudes":True,
        "rotation_sign_basis":"For positive-z pumping, relative-flow tangent follows r*dtheta/dz e_theta + e_z; rotor rotation has the opposite sign to CAD twist.",
        "couette_benchmark_rotation":"Independent positive-Omega cylindrical reference; not an implicit physical rotor pumping-direction convention."}


def default_designs(rpm: float=1200.) -> dict[str,AeroConfig]:
    b=AeroConfig(rpm=rpm)
    return {
        "banded_proxy":b,
        "small_splitters":replace(b,name="small_splitters",splitter_count_per_passage=1,splitter_span_fraction=.2),
        "large_splitters":replace(b,name="large_splitters",splitter_count_per_passage=1,splitter_span_fraction=.4),
        "conventional_equal_blades":replace(b,name="conventional_equal_blades",banded=False),
        "conventional_equal_envelope":replace(b,name="conventional_equal_envelope",banded=False,tip_radius_m=.080),
        "conventional_equal_clearance":replace(b,name="conventional_equal_clearance",banded=False,housing_radius_m=.079)}


def matching_contract(c:AeroConfig)->dict:
    validate_aero(c)
    area=math.pi*(c.tip_radius_m**2-c.hub_radius_m**2)
    return {"name":c.name,"rpm":c.rpm,"hub_radius_m":c.hub_radius_m,"blade_tip_radius_m":c.tip_radius_m,
        "housing_radius_m":c.housing_radius_m,"swept_annulus_m2":area,"open_flow_area_m2":_open_area(c),
        "axial_solid_blockage_fraction":1-_open_area(c)/area,
        "unresolved_free_gap_area_m2":0. if c.banded else math.pi*(c.housing_radius_m**2-c.tip_radius_m**2),
        "throughflow_distribution_assumption":"All useful flow traverses the modeled blade-passage annulus with uniform axial speed; separate conventional free-gap throughflow and radial redistribution are unresolved.",
        "blade_free_tip_gap_m":None if c.banded else c.housing_radius_m-c.tip_radius_m,
        "ring_housing_gap_m":c.housing_radius_m-c.ring_outer_radius_m if c.banded else None,
        "ring_present":c.banded,"not_a_measured_prototype_geometry":True,
        "kinematic_convention":kinematic_convention(c),"pressure_definition":dict(PRESSURE_DEFINITION)}


@lru_cache(maxsize=128)
def _gauss(n):
    return np.polynomial.legendre.leggauss(n)


def _radial_quadrature(c):
    lo,hi=c.hub_radius_m,c.tip_radius_m
    split=hi-c.splitter_span_fraction*(hi-lo)
    cuts={lo,hi,lo+c.root_flare_span_m,hi-c.root_flare_span_m}
    if c.splitter_count_per_passage:
        cuts.add(split)
    cuts=sorted(cuts)
    radii,weights,counts=[],[],[]
    for a,b in zip(cuts,cuts[1:]):
        if b<=a:
            continue
        count=c.blade_count*c.splitter_count_per_passage if (a+b)/2>split else 0
        n=max(4,round(c.radial_stations*(b-a)/(hi-lo)))
        x,w=_gauss(n)
        radii.extend((.5*(a+b)+.5*(b-a)*x).tolist())
        weights.extend((.5*(b-a)*w).tolist())
        counts.extend([count]*n)
    return radii,weights,counts


def _core(c,gross_flow,*,profiles=False):
    area=_open_area(c)
    axial=gross_flow/area
    omega=c.rpm*math.tau/60
    radii,weights,split_counts=_radial_quadrature(c)
    twist,limit=math.radians(c.twist_deg),math.radians(c.incidence_limit_deg)
    force=torque=profile_power=swirl_power=0.
    min_alpha,max_alpha,max_solid=math.inf,-math.inf,0.
    min_re,max_re,max_mach,max_residual=math.inf,0.,0.,0.
    station_rows=[]
    for radius,weight,split_count in zip(radii,weights,split_counts):
        chord=math.hypot(c.axial_length_m,radius*twist)
        beta=math.atan2(c.axial_length_m,radius*twist)
        u=omega*radius
        width=math.tau*radius-c.blade_count*_thickness(c,radius)-split_count*_thickness(c,radius,True)
        def terms(swirl):
            tangent=u-.5*swirl
            speed=math.hypot(axial,tangent)
            phi=math.atan2(axial,tangent)
            alpha=beta-phi
            # Clipping only allows root finding. Out-of-domain converged points
            # are discarded by evaluate_point, never published as fan curves.
            cl=c.lift_slope_per_rad*max(-limit,min(limit,alpha))
            scl=c.splitter_lift_effectiveness*cl
            lift=c.blade_count*cl+split_count*scl
            drag=c.blade_count*(c.profile_cd0+c.profile_cd2*cl*cl)+split_count*(c.profile_cd0+c.profile_cd2*scl*scl)
            ct=lift*math.sin(phi)+drag*math.cos(phi)
            ca=lift*math.cos(phi)-drag*math.sin(phi)
            predicted=.5*speed*speed*chord*ct/(axial*width)
            return speed,phi,alpha,ca,ct,drag,predicted
        f0=-terms(0.)[-1]
        f1=2*u-terms(2*u)[-1]
        if f0>0 or f1<0:
            return {"root_failed":True}
        swirl=0. if f0==0 else brentq(lambda s:s-terms(s)[-1],0,2*u,xtol=1e-11,rtol=1e-12)
        speed,phi,alpha,normal,tangential,drag,predicted=terms(swirl)
        factor=.5*c.density_kg_m3*speed*speed*chord
        force+=factor*normal*weight
        torque+=factor*tangential*radius*weight
        profile_power+=factor*drag*speed*weight
        local_mass=c.density_kg_m3*axial*width*weight
        swirl_power+=.5*local_mass*swirl*swirl
        alpha_deg=math.degrees(alpha)
        min_alpha,max_alpha=min(min_alpha,alpha_deg),max(max_alpha,alpha_deg)
        solidity=(c.blade_count+split_count)*chord/(math.tau*radius)
        max_solid=max(max_solid,solidity)
        reynolds=c.density_kg_m3*speed*chord/c.dynamic_viscosity_pa_s
        min_re,max_re=min(min_re,reynolds),max(max_re,reynolds)
        max_mach=max(max_mach,speed/343)
        max_residual=max(max_residual,abs(swirl-predicted))
        if profiles:
            station_rows.append({"radius_m":radius,"beta_deg":math.degrees(beta),"incidence_deg":alpha_deg,
                "exit_swirl_m_s":swirl,"solidity":solidity,"chord_m":chord,"reynolds":reynolds,
                "local_splitter_count":split_count})
    pressure=force/area
    power=torque*omega
    fraction=0. if c.banded else -math.expm1(-c.tip_loss_coefficient*(c.housing_radius_m-c.tip_radius_m)/(c.tip_radius_m-c.hub_radius_m))
    tip_loss=max(0.,pressure)*fraction
    return {"root_failed":False,"pressure_pa":pressure-tip_loss,"blade_power_w":power,
        "tip_loss_power_w":gross_flow*tip_loss,"swirl_power_w":swirl_power,"profile_loss_power_w":profile_power,
        "core_energy_residual_w":power-gross_flow*pressure-swirl_power-profile_power,
        "min_incidence_deg":min_alpha,"max_incidence_deg":max_alpha,"max_solidity":max_solid,
        "min_reynolds":min_re,"max_reynolds":max_re,"max_relative_mach":max_mach,
        "swirl_root_residual_m_s":max_residual,"stations":station_rows}


def _gap_closure(c):
    base=exact_gap(AnnularGapConfig(inner_radius_m=c.ring_outer_radius_m,outer_radius_m=c.housing_radius_m,
        length_m=c.axial_length_m,density_kg_m3=c.density_kg_m3,dynamic_viscosity_pa_s=c.dynamic_viscosity_pa_s,
        rpm=c.rpm,delta_pressure_pa=1.))
    resistance=1/base["flow_m3_s"]
    area=math.pi*(c.housing_radius_m**2-c.ring_outer_radius_m**2)
    quadratic=.5*c.density_kg_m3*c.gap_entrance_loss_coefficient/area**2
    return resistance,quadratic,base["rotation_dissipation_w"]*c.ring_windage_multiplier


def _leakage(pressure,resistance,quadratic):
    p=max(pressure,0.)
    return 2*p/(resistance+math.sqrt(resistance*resistance+4*quadratic*p))


_PERFORMANCE_FIELDS=("pressure_pa","shaft_power_w","air_power_w","static_efficiency","gross_flow_m3_s",
    "leakage_flow_m3_s","ring_bypass_flow_m3_s","tip_leakage_flow_m3_s","swirl_power_w","profile_loss_power_w","tip_loss_power_w","ring_windage_power_w",
    "bypass_loss_power_w","energy_balance_relative","flow_coefficient","pressure_coefficient","power_coefficient")

PRESSURE_DEFINITION={
    "quantity":"model_static_to_static_pressure_rise",
    "stations":"Ideal blade-passage stream tube with equal open area and equal axial speed at inlet and outlet",
    "inlet_swirl":"zero",
    "axial_kinetic_energy_change":"zero by equal-area/equal-axial-speed assumption; no dynamic head subtraction is applied",
    "outlet_swirl_kinetic_power":"explicit separate term in shaft-power ledger",
    "efficiency_quantity":"eta_ss = useful delivered volume flow * model static-to-static pressure rise / shaft power",
    "not_equivalent_to":"outlet static pressure minus inlet total pressure, or an unspecified standards fan static-pressure installation",
    "measurement_mapping":"Requires declared external areas, static/total pressure channels, reference planes and mixing/recovery treatment; no generic correction is assumed",
    "flow_mapping":"Delivered flow differs from gross blade-passage flow only under the assigned band-bypass closure; free-tip leakage volume, free-gap throughflow and mixing are not separately solved or measured",
}


def evaluate_point(config:AeroConfig,flow_m3_s:float,*,include_profiles:bool=False)->dict:
    validate_aero(config)
    if isinstance(flow_m3_s,bool) or not isinstance(flow_m3_s,(int,float)) or not math.isfinite(flow_m3_s) or not 0<=flow_m3_s<=1e12:
        raise ValueError("flow_m3_s must be finite and nonnegative within the numerical implementation range")
    c=config
    result={"model":"uncalibrated_helical_blade_element_scenario_v1","name":c.name,"rpm":c.rpm,
        "kinematic_convention":kinematic_convention(c),
        "pressure_definition":dict(PRESSURE_DEFINITION),
        "flow_m3_s":flow_m3_s,"supported":False,"status":"outside_model_domain",
        **{k:None for k in _PERFORMANCE_FIELDS},
        "leakage_quantity_note":"leakage_flow_m3_s is outer-ring bypass only; conventional tip-leakage volume is not modelled, and its energy effect is an assumed loss closure.",
        "throughflow_distribution_note":"Uniform axial flow places all useful flow in the modeled blade annulus. Conventional free-gap throughflow and radial redistribution are unresolved beyond the assumed tip-loss closure; this can bias comparisons even with exact energy closure.",
        "flags":["uncalibrated_polar_and_losses","no_blade_resolved_CFD","no_measured_fan_curve",
                 "no_acoustic_prediction","not_a_rotor_safety_assessment","radial_sweep_and_3D_secondary_flow_unresolved",
                 "conventional_free_gap_throughflow_distribution_unresolved"]}
    if flow_m3_s==0 or c.rpm==0:
        if flow_m3_s==0 and c.rpm==0:
            result.update(status="stopped",pressure_pa=0.,shaft_power_w=0.,air_power_w=0.,gross_flow_m3_s=0.,leakage_flow_m3_s=0.,ring_bypass_flow_m3_s=0.)
            result["reason"]="Stopped state; no fan performance or efficiency is inferred."
        else:
            result["reason"]="Shutoff, passive forced flow, and zero-throughflow recirculation are outside this model."
        return result
    gross,ring_power=flow_m3_s,0.
    if c.banded:
        resistance,quadratic,ring_power=_gap_closure(c)
        def mass_residual(q):
            core=_core(c,q)
            if core["root_failed"]:
                raise ValueError("Bypass balance reached an unsupported swirl branch")
            return q-flow_m3_s-_leakage(core["pressure_pa"],resistance,quadratic)
        try:
            lower_residual=mass_residual(flow_m3_s)
            if lower_residual<0:
                # Search for a genuine supported upper state. A failed blade
                # root is not a zero-pressure state and must not create a
                # discontinuous artificial zero in the bypass equation.
                upper=flow_m3_s+max(-2*lower_residual,.05*flow_m3_s)
                bracketed=False
                for _ in range(32):
                    try:
                        upper_residual=mass_residual(upper)
                    except ValueError:
                        upper=(flow_m3_s+upper)/2
                        continue
                    if upper_residual>0:
                        bracketed=True
                        break
                    upper=flow_m3_s+1.5*(upper-flow_m3_s)
                if not bracketed:
                    result["reason"]="No supported bracket for the positive-flow bypass balance."
                    return result
                gross=brentq(mass_residual,flow_m3_s,upper,xtol=1e-12,rtol=1e-10)
        except ValueError:
            result["reason"]="Bypass balance crossed an unsupported swirl branch."
            return result
    core=_core(c,gross,profiles=include_profiles)
    if core["root_failed"]:
        result["reason"]="No positive motoring swirl solution; windmilling/reverse-torque branches are not modelled."
        return result
    result["diagnostics"]={k:core[k] for k in ("min_incidence_deg","max_incidence_deg","max_solidity",
        "min_reynolds","max_reynolds","max_relative_mach","swirl_root_residual_m_s")}
    bypass_residual=(gross-flow_m3_s-_leakage(core["pressure_pa"],resistance,quadratic)) if c.banded else 0.
    result["diagnostics"]["bypass_balance_residual_m3_s"]=bypass_residual
    if abs(bypass_residual)>max(1e-10,1e-7*gross):
        result["reason"]="Bypass mass balance did not meet the numerical residual criterion."
        return result
    if core["max_solidity"]>1:
        result["flags"].append("high_solidity_cascade_effects_unvalidated")
    if max(abs(core["min_incidence_deg"]),abs(core["max_incidence_deg"]))>c.incidence_limit_deg+1e-8:
        result["reason"]="At least one station exceeds the declared incidence domain; no stalled extrapolation is returned."
        return result
    if core["max_relative_mach"]>=.3:
        result["reason"]="Relative Mach number exceeds the incompressible screening domain."
        return result
    if core["pressure_pa"]<=0 or core["blade_power_w"]<=0:
        result["reason"]="Nonpositive-pressure or nonmotoring branch; outside this pressure-producing scenario."
        return result
    pressure=core["pressure_pa"]
    leaked=gross-flow_m3_s
    shaft=core["blade_power_w"]+ring_power
    air=pressure*flow_m3_s
    bypass=pressure*leaked
    ledger=air+bypass+core["swirl_power_w"]+core["profile_loss_power_w"]+core["tip_loss_power_w"]+ring_power
    speed=c.rpm*math.tau/60*c.tip_radius_m
    annulus=math.pi*(c.tip_radius_m**2-c.hub_radius_m**2)
    result.update(supported=True,status="conditional_scenario_only",pressure_pa=pressure,
        shaft_power_w=shaft,air_power_w=air,static_efficiency=air/shaft,gross_flow_m3_s=gross,
        leakage_flow_m3_s=leaked,ring_bypass_flow_m3_s=leaked,swirl_power_w=core["swirl_power_w"],profile_loss_power_w=core["profile_loss_power_w"],
        tip_loss_power_w=core["tip_loss_power_w"],ring_windage_power_w=ring_power,bypass_loss_power_w=bypass,
        energy_balance_relative=abs(shaft-ledger)/shaft,flow_coefficient=flow_m3_s/(annulus*speed),
        pressure_coefficient=pressure/(c.density_kg_m3*speed*speed),
        power_coefficient=shaft/(c.density_kg_m3*annulus*speed**3))
    if include_profiles:
        result["stations"]=core["stations"]
    result["reason"]="Solution within chosen incidence domain; empirical validity is not established."
    return result


def fan_curve(config:AeroConfig,flows_m3_s:Iterable[float]|None=None,*,n_points:int=49)->dict:
    validate_aero(config)
    if isinstance(n_points,bool) or not isinstance(n_points,int) or not 3<=n_points<=501:
        raise ValueError("n_points must be an integer between 3 and 501")
    if flows_m3_s is None:
        pitch=config.rpm*math.tau/60*config.axial_length_m/math.radians(config.twist_deg)
        flows=np.linspace(.05,1.15,n_points)*_open_area(config)*pitch
    else:
        flows=list(flows_m3_s)
        if len(flows)>501:
            raise ValueError("at most 501 flow points are supported")
    rows=[evaluate_point(config,float(q)) for q in flows]
    return {"config":asdict(config),"matching":matching_contract(config),"rows":rows,
        "supported_points":sum(r["supported"] for r in rows),
        "interpretation":"Conditional scenarios, not measured or validated fan curves; unsupported points remain null."}


def compare_designs(configs:Mapping[str,AeroConfig]|None=None,flows_m3_s:Iterable[float]|None=None,
                    *,rpm:float=1200.,n_points:int=49)->dict:
    designs=default_designs(rpm) if configs is None else dict(configs)
    if not designs or len(designs)>12:
        raise ValueError("provide between 1 and 12 designs")
    if isinstance(n_points,bool) or not isinstance(n_points,int) or not 3<=n_points<=501:
        raise ValueError("n_points must be an integer between 3 and 501")
    flows=list(flows_m3_s) if flows_m3_s is not None else None
    if flows is None:
        reference=next(iter(designs.values()))
        validate_aero(reference)
        pitch=reference.rpm*math.tau/60*reference.axial_length_m/math.radians(reference.twist_deg)
        flows=(np.linspace(.05,1.15,n_points)*_open_area(reference)*pitch).tolist()
    return {"model":"comparative_conditional_scenarios_v1",
        "comparison_basis":"same delivered volumetric-flow samples; per-design RPM and matching geometry explicit",
        "curves":{name:fan_curve(c,flows) for name,c in designs.items()},"physical_ranking_established":False}


def match_shaft_power(config:AeroConfig,flow_m3_s:float,target_power_w:float,
                      rpm_bounds:tuple[float,float]=(300.,3000.))->dict:
    """Bounds are numerical search bounds, not verified operating limits."""
    validate_aero(config)
    if isinstance(target_power_w,bool) or not math.isfinite(target_power_w) or target_power_w<=0:
        raise ValueError("target_power_w must be finite and positive")
    if len(rpm_bounds)!=2 or not all(math.isfinite(x) for x in rpm_bounds) or not 0<rpm_bounds[0]<rpm_bounds[1]:
        raise ValueError("rpm_bounds must contain two increasing finite positive values")
    samples=[(float(rpm),evaluate_point(replace(config,rpm=float(rpm)),flow_m3_s))
        for rpm in np.linspace(*rpm_bounds,33)]
    exact_matches=[point for _,point in samples if point["supported"] and abs(point["shaft_power_w"]-target_power_w)<=1e-10*max(1.,target_power_w)]
    if len(exact_matches)==1:
        return {"status":"conditional_match","target_power_w":target_power_w,"flow_m3_s":flow_m3_s,
            "match":exact_matches[0],"interpretation":"A sampled model match, not an operating recommendation."}
    brackets=[]
    for (a,ra),(b,rb) in zip(samples,samples[1:]):
        if ra["supported"] and rb["supported"]:
            pa,pb=ra["shaft_power_w"],rb["shaft_power_w"]
            if pa<=target_power_w<=pb and pb>pa:
                brackets.append((a,b))
    if len(brackets)!=1:
        return {"status":"unavailable","match":None,"target_power_w":target_power_w,"flow_m3_s":flow_m3_s,
            "reason":"No unique increasing supported shaft-power bracket in the numerical search interval."}
    def residual(rpm):
        point=evaluate_point(replace(config,rpm=float(rpm)),flow_m3_s)
        if not point["supported"]:
            raise ValueError("Power search crossed an unsupported branch")
        return point["shaft_power_w"]-target_power_w
    rpm=brentq(residual,*brackets[0],xtol=1e-7)
    return {"status":"conditional_match","target_power_w":target_power_w,"flow_m3_s":flow_m3_s,
        "match":evaluate_point(replace(config,rpm=rpm),flow_m3_s),
        "interpretation":"Same flow and shaft power under chosen closures; not an operating recommendation."}



def matched_power_comparison(configs:Mapping[str,AeroConfig]|None=None,*,
                             flows_m3_s:Iterable[float]=(.05,.065,.075),
                             power_factors:Iterable[float]=(.8,1.,1.2),
                             reference_name:str="conventional_equal_blades",
                             rpm_bounds:tuple[float,float]=(600.,2400.))->dict:
    """Same useful flow and shaft input; each design has a different solved RPM.

    Targets are factors of the reference's shaft power at its stated baseline
    RPM. Those baseline conditions select a numerical duty grid; neither the
    targets nor solved speeds are recommended physical operating conditions.
    """
    designs=default_designs() if configs is None else dict(configs)
    if not designs or len(designs)>12 or reference_name not in designs:
        raise ValueError("provide 1..12 designs including the named reference")
    flows,factors=list(flows_m3_s),list(power_factors)
    if not 1<=len(flows)<=12 or not 1<=len(factors)<=8:
        raise ValueError("provide 1..12 flow values and 1..8 power factors")
    if any(isinstance(f,bool) or not isinstance(f,(int,float)) or not math.isfinite(f) or f<=0 for f in factors):
        raise ValueError("power factors must be finite positive values")
    for c in designs.values():
        validate_aero(c)
    rows=[]
    for flow_index,flow in enumerate(flows):
        reference=evaluate_point(designs[reference_name],flow)
        for factor_index,factor in enumerate(factors):
            target=reference["shaft_power_w"]*factor if reference["supported"] else None
            for name,c in designs.items():
                match=match_shaft_power(c,flow,target,rpm_bounds) if target is not None else {
                    "status":"unavailable","match":None,"reason":"Reference baseline is outside the supported model domain."}
                point=match.get("match")
                rows.append({"flow_index":flow_index,"power_factor_index":factor_index,
                    "name":name,"reference_name":reference_name,"flow_m3_s":flow,"power_factor":factor,
                    "reference_baseline_rpm":designs[reference_name].rpm,"target_shaft_power_w":target,
                    "status":match["status"],"matched_rpm":point["rpm"] if point else None,
                    "pressure_pa":point["pressure_pa"] if point else None,
                    "shaft_power_w":point["shaft_power_w"] if point else None,
                    "static_efficiency":point["static_efficiency"] if point else None,
                    "shaft_power_residual_w":point["shaft_power_w"]-target if point else None,
                    "reason":match.get("reason",match.get("interpretation","")),
                    "matched_point":point})
    paired=[]
    by_id={(row["flow_index"],row["power_factor_index"],row["name"]):row for row in rows}
    for row in rows:
        if row["name"]==reference_name:
            continue
        ref=by_id[(row["flow_index"],row["power_factor_index"],reference_name)]
        if row["matched_point"] is not None and ref["matched_point"] is not None:
            paired.append({"name":row["name"],"reference":reference_name,
                "flow_m3_s":row["flow_m3_s"],"target_shaft_power_w":row["target_shaft_power_w"],
                "design_rpm":row["matched_rpm"],"reference_rpm":ref["matched_rpm"],
                "pressure_delta_pa":row["pressure_pa"]-ref["pressure_pa"],
                "static_efficiency_delta":row["static_efficiency"]-ref["static_efficiency"]})
    return {"model":"matched_shaft_input_conditional_scenarios_v1",
        "comparison_basis":"Same useful volumetric flow and shaft input power; RPM solved separately for every design.",
        "speed_is_matched":False,"reference_name":reference_name,
        "search_rpm_bounds":list(rpm_bounds),"flows_m3_s":flows,"power_factors":factors,
        "configurations":{name:asdict(c) for name,c in designs.items()},
        "matching":{name:matching_contract(c) for name,c in designs.items()},
        "rows":rows,"paired":paired,"matched_rows":sum(r["matched_point"] is not None for r in rows),
        "physical_ranking_established":False,
        "interpretation":"Conditional matches under uncalibrated closures. Solved RPMs are numerical outputs, not verified operating limits or recommendations. Unsupported roots remain unavailable."}


def uncertainty_comparison(configs:Mapping[str,AeroConfig]|None=None,*,flow_m3_s:float=.075,
                           samples:int=128,seed:int=50401,
                           closure_ranges:Mapping[str,Iterable[float]]|None=None)->dict:
    """Paired sensitivity draws, NOT confidence intervals or physical probability."""
    if isinstance(samples,bool) or not isinstance(samples,int) or not 8<=samples<=4096:
        raise ValueError("samples must be an integer between 8 and 4096")
    if isinstance(seed,bool) or not isinstance(seed,int) or seed<0:
        raise ValueError("seed must be a nonnegative integer")
    designs=default_designs() if configs is None else dict(configs)
    if not designs or len(designs)>12:
        raise ValueError("provide between 1 and 12 designs")
    for c in designs.values():
        validate_aero(c)
    ranges=dict(DEFAULT_CLOSURE_RANGES)
    if closure_ranges is not None:
        if not isinstance(closure_ranges,Mapping):
            raise ValueError("closure_ranges must be a mapping of known closure names to two ordered bounds")
        unknown=set(closure_ranges)-set(ranges)
        if unknown:
            raise ValueError(f"Unknown closure range names: {sorted(map(str,unknown))}")
        for key,bounds in closure_ranges.items():
            if isinstance(bounds,(str,bytes)):
                raise ValueError(f"{key} range must contain two finite numeric bounds")
            try:
                values=list(bounds)
            except TypeError as exc:
                raise ValueError(f"{key} range must contain two finite numeric bounds") from exc
            if len(values)!=2 or any(isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) for x in values) or not values[0]<values[1]:
                raise ValueError(f"{key} range requires two finite strictly increasing bounds")
            ranges[key]=tuple(float(x) for x in values)
    # Endpoint validation covers the independent admissible intervals of these
    # seven closures. Geometry and the incidence-domain rule are not sampled.
    for c in designs.values():
        for endpoint in (0,1):
            validate_aero(replace(c,**{key:bounds[endpoint] for key,bounds in ranges.items()}))
    rng=np.random.default_rng(seed)
    draws,rows=[],[]
    for sample in range(samples):
        shared={key:float(rng.uniform(lo,hi)) for key,(lo,hi) in ranges.items()}
        draws.append({"sample":sample,**shared})
        for name,c in designs.items():
            point=evaluate_point(replace(c,**shared),flow_m3_s)
            rows.append({"sample":sample,"name":name,"supported":point["supported"],
                "pressure_pa":point["pressure_pa"],"shaft_power_w":point["shaft_power_w"],
                "static_efficiency":point["static_efficiency"],"reason":point["reason"]})
    summaries={}
    for name in designs:
        valid=[r for r in rows if r["name"]==name and r["supported"]]
        summaries[name]={"supported_samples":len(valid),"total_samples":samples,
            **{quantity:{"p05":float(np.quantile([r[quantity] for r in valid],.05)),
                         "median":float(np.median([r[quantity] for r in valid])),
                         "p95":float(np.quantile([r[quantity] for r in valid],.95))} if valid else None
               for quantity in ("pressure_pa","shaft_power_w","static_efficiency")}}
    reference="conventional_equal_blades" if "conventional_equal_blades" in designs else next(iter(designs))
    by_id={(r["sample"],r["name"]):r for r in rows}
    paired=[]
    for name in designs:
        if name==reference:
            continue
        delta=[by_id[(i,name)]["static_efficiency"]-by_id[(i,reference)]["static_efficiency"]
            for i in range(samples) if by_id[(i,name)]["supported"] and by_id[(i,reference)]["supported"]]
        paired.append({"name":name,"reference":reference,"paired_supported_samples":len(delta),
            "efficiency_delta_p05":float(np.quantile(delta,.05)) if delta else None,
            "efficiency_delta_median":float(np.median(delta)) if delta else None,
            "efficiency_delta_p95":float(np.quantile(delta,.95)) if delta else None,
            "fraction_of_selected_scenarios_with_higher_efficiency":sum(x>0 for x in delta)/len(delta) if delta else None})
    return {"model":"paired_closure_sensitivity_v1","seed":seed,"samples":samples,"flow_m3_s":flow_m3_s,
        "configurations":{name:asdict(c) for name,c in designs.items()},
        "matching":{name:matching_contract(c) for name,c in designs.items()},
        "comparison_basis":"Same delivered flow and paired closure draws; RPM and geometry are recorded per design and are not silently forced equal.",
        "ranges":ranges,"summaries":summaries,"paired":paired,"draws":draws,"rows":rows,
        "sampling":{"distribution":"uniform","independent_between_parameters":True,
            "shared_draws_across_designs":True,"range_basis":"analyst_selected_not_measured"},
        "physical_ranking_established":False,
        "interpretation":"Independent uniform draws over analyst-selected closure ranges. Quantiles/fractions describe this set only, not physical benefit probability or experimental uncertainty. Unsupported scenarios are counted and excluded, conditioning every summary."}


def mechanism_tradeoff_map(*,banded_config:AeroConfig|None=None,
                          reference_config:AeroConfig|None=None,flow_m3_s:float=.075,
                          tip_loss_coefficients:Iterable[float]|None=None,
                          windage_multipliers:Iterable[float]|None=None)->dict:
    """Deterministic closure tradeoff at fixed flow/RPM, without sample weights.

    This is not a map of physical benefit probability. Only two uncalibrated
    coefficients change; every other model assumption is held at its recorded
    value. The returned zero contour is conditional on precisely those values.
    """
    designs=default_designs()
    band=designs["banded_proxy"] if banded_config is None else banded_config
    ref=designs["conventional_equal_blades"] if reference_config is None else reference_config
    for c in (band,ref):
        validate_aero(c)
    if not band.banded or ref.banded:
        raise ValueError("provide one banded design and one free-tip reference")
    if band.rpm!=ref.rpm or band.density_kg_m3!=ref.density_kg_m3 or band.dynamic_viscosity_pa_s!=ref.dynamic_viscosity_pa_s:
        raise ValueError("tradeoff map requires equal RPM and fluid properties")
    tips=list(np.linspace(0.,8.,17)) if tip_loss_coefficients is None else list(tip_loss_coefficients)
    winds=list(np.linspace(1.,20.,20)) if windage_multipliers is None else list(windage_multipliers)
    for name,values in (("tip_loss_coefficients",tips),("windage_multipliers",winds)):
        if not 2<=len(values)<=101 or any(isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or x<0 for x in values):
            raise ValueError(f"{name} requires 2..101 finite nonnegative values")
        if any(b<=a for a,b in zip(values,values[1:])):
            raise ValueError(f"{name} must be strictly increasing")
    band_points=[evaluate_point(replace(band,ring_windage_multiplier=float(w)),flow_m3_s) for w in winds]
    ref_points=[evaluate_point(replace(ref,tip_loss_coefficient=float(k)),flow_m3_s) for k in tips]
    rows,contour=[],[]
    for ki,(tip,rp) in enumerate(zip(tips,ref_points)):
        for wi,(wind,bp) in enumerate(zip(winds,band_points)):
            supported=bp["supported"] and rp["supported"]
            rows.append({"tip_loss_index":ki,"windage_index":wi,"tip_loss_coefficient":float(tip),
                "ring_windage_multiplier":float(wind),"supported":supported,
                "banded_static_efficiency":bp["static_efficiency"] if bp["supported"] else None,
                "reference_static_efficiency":rp["static_efficiency"] if rp["supported"] else None,
                "efficiency_delta":bp["static_efficiency"]-rp["static_efficiency"] if supported else None,
                "banded_reason":bp["reason"],"reference_reason":rp["reason"]})
        entry={"tip_loss_coefficient":float(tip),"ring_windage_multiplier":None,
            "status":"outside_supported_grid","efficiency_delta_residual":None}
        low,high=band_points[0],band_points[-1]
        if rp["supported"] and low["supported"] and high["supported"]:
            target=rp["static_efficiency"]
            lo_delta,hi_delta=low["static_efficiency"]-target,high["static_efficiency"]-target
            if lo_delta*hi_delta<=0:
                def residual(wind):
                    point=evaluate_point(replace(band,ring_windage_multiplier=float(wind)),flow_m3_s)
                    if not point["supported"]:
                        raise ValueError("Zero contour crossed unsupported model branch")
                    return point["static_efficiency"]-target
                root=brentq(residual,float(winds[0]),float(winds[-1]),xtol=1e-10)
                entry.update({"ring_windage_multiplier":root,"status":"conditional_equal_efficiency",
                    "efficiency_delta_residual":residual(root)})
        contour.append(entry)
    return {"model":"deterministic_ring_tip_loss_tradeoff_v1","flow_m3_s":flow_m3_s,"rpm":band.rpm,
        "configurations":{"banded":asdict(band),"reference":asdict(ref)},
        "matching":{"banded":matching_contract(band),"reference":matching_contract(ref)},
        "comparison_basis":"Same delivered flow, RPM and fluid; exact geometry matching contracts recorded separately.",
        "tip_loss_coefficients":[float(x) for x in tips],"windage_multipliers":[float(x) for x in winds],
        "rows":rows,"zero_delta_contour":contour,"supported_rows":sum(r["supported"] for r in rows),
        "physical_ranking_established":False,"scenario_weights":None,
        "interpretation":"Deterministic change in two uncalibrated closures with all other assumptions fixed. The zero contour is conditional, not a measured break-even threshold, confidence bound or probability map."}


def _write_json(path,value):
    Path(path).write_text(json.dumps(value,indent=2,allow_nan=False)+"\n",encoding="utf-8")


def _write_csv(path,rows):
    if rows:
        with Path(path).open("w",newline="",encoding="utf-8") as handle:
            writer=csv.DictWriter(handle,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def run_aero_campaign(output_dir:str|Path,*,samples:int=128,seed:int=50401)->dict:
    out=Path(output_dir)
    out.mkdir(parents=True,exist_ok=True)
    convergence=gap_convergence()
    _write_json(out/"gap_convergence.json",convergence)
    _write_csv(out/"gap_convergence.csv",convergence["rows"])
    cases=[]
    for gap_mm in (.25,.5,1.,2.):
        for rpm in (300.,900.,1800.):
            for pressure in (10.,50.,150.):
                cfg=AnnularGapConfig(outer_radius_m=.080+gap_mm/1000,rpm=rpm,delta_pressure_pa=pressure,cells=128)
                r=solve_annular_gap(cfg,include_profiles=False)
                cases.append({"gap_mm":gap_mm,"rpm":rpm,"pressure_pa":pressure,"flow_m3_s":r["flow_m3_s"],
                    "inner_rotation_power_w":r["inner_rotation_power_w"],"axial_reynolds":r["axial_reynolds_hydraulic_diameter"],
                    "rotational_reynolds":r["rotational_reynolds_inner_gap"],
                    "flow_relative_error":r["verification"]["flow_relative_error"],"status":r["status"]})
    _write_json(out/"gap_sweep.json",{"rows":cases,"interpretation":"36 laminar base-flow cases; no validation of real gap flow, entrance, instability or turbulence."})
    _write_csv(out/"gap_sweep.csv",cases)
    curves=compare_designs(n_points=49)
    _write_json(out/"fan_scenarios.json",curves)
    fields=("name","rpm","flow_m3_s","supported","status","pressure_pa","shaft_power_w",
        "static_efficiency","leakage_flow_m3_s","energy_balance_relative")
    curve_rows=[{k:row[k] for k in fields} for curve in curves["curves"].values() for row in curve["rows"]]
    _write_csv(out/"fan_scenarios.csv",curve_rows)
    sensitivity=uncertainty_comparison(samples=samples,seed=seed)
    _write_json(out/"closure_sensitivity.json",sensitivity)
    _write_csv(out/"closure_sensitivity.csv",sensitivity["rows"])
    _write_csv(out/"closure_draws.csv",sensitivity["draws"])
    matched=matched_power_comparison()
    _write_json(out/"matched_power_scenarios.json",matched)
    _write_csv(out/"matched_power_scenarios.csv",[{k:v for k,v in row.items() if k!="matched_point"} for row in matched["rows"]])
    tradeoff=mechanism_tradeoff_map()
    _write_json(out/"mechanism_tradeoff.json",tradeoff)
    _write_csv(out/"mechanism_tradeoff.csv",tradeoff["rows"])
    _write_csv(out/"mechanism_zero_contour.csv",tradeoff["zero_delta_contour"])
    summary={"status":"executed_model_research_not_physical_qualification","seed":seed,
        "annular_gap_cases":len(cases),"curve_points":len(curve_rows),
        "supported_curve_points":sum(r["supported"] for r in curve_rows),
        "closure_scenario_evaluations":samples*len(curves["curves"]),
        "matched_power_grid_rows":len(matched["rows"]),"matched_power_supported_rows":matched["matched_rows"],
        "mechanism_tradeoff_rows":len(tradeoff["rows"]),"mechanism_tradeoff_supported_rows":tradeoff["supported_rows"],
        "fine_grid_flow_relative_error":convergence["rows"][-1]["flow_relative_error"],
        "fine_grid_torque_relative_error":convergence["rows"][-1]["torque_relative_error"],
        "paired_efficiency_sensitivity":sensitivity["paired"],"physical_ranking_established":False,
        "limitations":["No prototype CAD or measured fan curve","No calibrated polar/loss coefficients",
            "No blade-resolved CFD, aeroacoustics or rotor safety qualification","No shutoff/stall extrapolation"]}
    _write_json(out/"aerodynamics_summary.json",summary)
    source_paths=[Path(__file__),Path(__file__).with_name("annular_gap.py"),Path(__file__).with_name("geometry.py")]
    manifest={"executed_at_utc":datetime.now(timezone.utc).isoformat(),
        "entry_point":"archimedefan.aerodynamics.run_aero_campaign",
        "arguments":{"samples":samples,"seed":seed},
        "runtime":{"python":platform.python_version(),"numpy":np.__version__,"scipy":scipy.__version__},
        "source_sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in source_paths if p.is_file()},
        "output_sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.iterdir())
            if p.is_file() and p.name!="run_manifest.json"},
        "physical_data_present":False,"physical_rotor_qualification":False}
    _write_json(out/"run_manifest.json",manifest)
    return summary
