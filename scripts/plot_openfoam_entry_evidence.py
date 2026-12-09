#!/usr/bin/env python3
"""Plot the saved finite-end numerical evidence; never run a solver."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,default=Path('results/openfoam_entry/finite_end_evidence.json'))
    parser.add_argument('--output',type=Path,default=Path('results/openfoam_entry/finite_end_comparison'))
    args=parser.parse_args();data=json.loads(args.input.read_text());rows={r['id']:r for r in data['rows']}
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,
                         'svg.fonttype':'none','savefig.facecolor':'white'})
    fig,axes=plt.subplots(1,3,figsize=(14,4.9),constrained_layout=True)
    for rpm,style,label in [(0,'o-','N16, 0 RPM'),(10,'s--','N16, 10 RPM')]:
        selected=[rows[f'canonical_L{length}_G10_rpm{rpm}_n16'] for length in (5,20,60)]
        values=[r['conditional_excess_pressure_diagnostic']['actual_outlet_flow_over_throat_only_developed_flow'] for r in selected]
        axes[0].plot([5,20,60],values,style,label=label,lw=1.7,ms=5)
    selected=[rows['short_n32_rotating_resumed'],rows['long_n32_L60_G10_rpm10_n32']]
    axes[0].plot([5,60],[r['conditional_excess_pressure_diagnostic']['actual_outlet_flow_over_throat_only_developed_flow'] for r in selected],
                 'D',color='#bb6118',label='N32, 10 RPM',ms=6)
    axes[0].axhline(1,color='.6',ls=':',lw=1)
    axes[0].set(xlabel='Throat length / gap width',ylabel='Actual flow / throat-only developed flow',
                title='Finite ends add resistance\nG = 10 Pa/m boundary-input scale',ylim=(.75,1.025))
    axes[0].legend(frameon=False,fontsize=9)
    for key,label,color in [('short_rotating','L/g = 5, 10 RPM','#176989'),('long_rotating','L/g = 60, 10 RPM','#bb6118')]:
        g=data['grid_sensitivity'][key]
        axes[1].plot(g['radial_counts'],np.asarray(g['outlet_volume_flow_m3_s'])*1e6,'o-',label=label,color=color)
    axes[1].set(xlabel='Radial cells N (axial counts also refined)',ylabel='Actual outlet flow [mL/s]',
                title='Grid dependence exceeds iterative change',xticks=[8,16,32])
    axes[1].legend(frameon=False,fontsize=9)
    contrast=data['paired_short_rotation_contrast']
    axes[2].plot([r['radial_cells'] for r in contrast],[100*r['relative_rotation_contrast'] for r in contrast],
                 'o-',color='#755391')
    axes[2].set(xlabel='Radial cells N (axial counts also refined)',ylabel='Paired flow change, 10 vs 0 RPM [%]',
                title='Small paired contrast is nonmonotone\nIt also changes the imposed inlet swirl',xticks=[8,16,32])
    for ax in axes:
        ax.grid(alpha=.18)
    fig.suptitle('Executed laminar rotating-cylinder / housing-throat proxy\nConditional boundary-value results; no fan, ring-end or stability validation',fontsize=13)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    fig.savefig(args.output.with_suffix('.svg'))
    fig.savefig(args.output.with_suffix('.png'),dpi=180)
    plt.close(fig)


if __name__=='__main__':
    main()
