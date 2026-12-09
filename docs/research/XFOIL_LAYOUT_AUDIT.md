# Independent audit of the XFOIL transition-column contract

**The saved 6.99 campaign is consistent with its literal header and panel
geometry. The locally built official 6.996 source writes its side columns in
a different order from its own header.** The complete 6.996 viscous campaign
therefore remains withheld as an output-contract failure. This audit explains
the discrepancy; it does not repair the polar files or reclassify any point.

The executed [audit script](../../scripts/audit_xfoil_polar_layout.py) and
[full evidence record](../../results/independent_review/xfoil_polar_layout_audit.json)
preserve the raw-input hashes, source/archive hashes, individual case checks,
runtime and explicitly selected layouts. The script reads saved outputs and
does not run XFOIL. Its success is a data-contract check, not physical validation
of transition, separated flow, section drag or a fan performance model.

## Source-level finding

The inspected source came from the
[official XFOIL distribution](https://web.mit.edu/drela/Public/web/xfoil/),
specifically `xfoil6.996.tgz`, SHA-256
`0feb71b58070d8514d830fcb0b609a10a11399d362493d7b9bbfb7343dff3f23`.
The audit checks the inspected `iopol.f`, `xpol.f`, `xbl.f`, `xpanel.f`,
`PINDEX.INC` and `xfoil.f` byte for byte against that archive. No physics-source
modification is required to explain the observed output.

The selected side parameters are transition chord position, `JTN`, followed
by transition index, `JTI`. In `iopol.f`, the header iterates first over
parameter, then over the top/bottom sides. Its data-writing loop instead
iterates first over side, then over parameter. For this single-element case:

| Position after the five main polar columns | Printed header | Actual 6.996 writer value |
|---|---|---|
| First | Top_Xtr | Top_Xtr |
| Second | Bot_Xtr | Top_Itr |
| Third | Top_Itr | Bot_Xtr |
| Fourth | Bot_Itr | Bot_Itr |

The header's two-decimal version field rounds 6.996 to `7.00`; that string
alone must not select a different numerical or parsing contract. Executable
and source identities are retained separately.

In `xpol.f`, `JTN` receives `XOCTR`, whereas `JTI` receives `TINDEX`.
`XOCTR` is a chordwise coordinate obtained by evaluating the airfoil's
arc-length spline at the transition location and projecting onto the chord.
`TINDEX` is a **fractional, one-based contour-node index**. It is not an x/c
coordinate, a percentage, or the integer boundary-layer interval `ITRAN`.

`xpanel.f` maps the top boundary-layer stations to decreasing contour indices
toward the first trailing-edge point and the bottom stations to increasing
indices toward the final trailing-edge point. If
\(f=(\xi_{tr}-\xi_1)/(\xi_2-\xi_1)\) is the arc-length fraction in the
transition interval, `xbl.f` evaluates

\[
I_{tr,top}=I_{st}-I_{BL,tr}+3-f,\qquad
I_{tr,bottom}=I_{st}+I_{BL,tr}-2+f.
\]

For a contour ordered from upper trailing edge around the nose to lower
trailing edge, a fractional index near 4 and one near 77 can consequently
represent symmetric transition positions on an 80-node contour. There is no
reason for those indices to lie between zero and one.

## Independent geometric check of the actual outputs

The audit reads each `polar.dat` directly and independently reads its actual
`panelled.dat`; it does not import the laboratory's section parser. It checks
the saved `section.dat` against the specific unrotated unit-chord convention
used in these campaigns. It then linearly interpolates the contour's x
coordinate at each fractional index and compares it with the reported Xtr.

This interpolation is deliberately simpler than XFOIL's arc-length spline.
The declared absolute diagnostic tolerance is 0.002 chord, allowing printed
rounding and the geometric approximation. It is **not** a tolerance on
transition physics or aerodynamic accuracy. The actual consistent-layout
discrepancies are much smaller, about 0.0000575 chord or less. Arbitrary rotated,
scaled, asymmetric or multi-element profiles need their own explicit chord
mapping; this audit does not silently apply the unit-chord assumption to them.

The check was executed on all 192 curves from each campaign:

| Saved campaign and explicit layout | Written rows | Invalid fractional indices, sides | Xtr outside [0,1], sides | Rows passing both side checks | Maximum linear x discrepancy |
|---|---:|---:|---:|---:|---:|
| 6.99, literal printed header | 576 | 0 | 0 | 576 | 0.000053451 |
| 6.996, literal printed header | 574 | 256 | 256 | 210 | 105.601 |
| 6.996, source-explained side-major diagnostic | 574 | 0 | 0 | 574 | 0.000057493 |
| 6.99, deliberately wrong side-major diagnostic | 576 | 258 | 258 | 210 | 104.7934 |

The 6.996 campaign requested 576 points, but only 574 numerical rows were
written. The independent audit does not fill the two absent rows. The earlier
range-only reduction had marked 318 points as accepted and 258 unavailable;
those counts are retained as historical output, not as a qualified result.
Even the geometry check alone admits 210 rows under the wrong layout because
some transition locations coincide with trailing-edge endpoints. **Passing
an individual row cannot override an established writer/header inconsistency.**

For a concrete symmetric example, the 6.996 NACA0012, Reynolds number 10,000,
Ncrit 1, 80-node, zero-angle case writes the four values

\[
0.9279,\quad4.3445,\quad0.9279,\quad76.6555.
\]

The source-explained interpretation assigns x/c=0.9279 to both sides, with
fractional contour indices 4.3445 and 76.6555. The separate 6.99 run writes
0.9285, 0.9285, 3.8136, 77.1865 in the order its header states. Its actual
repanelling differs from the 6.996 executable's repanelling; these are distinct
executed campaigns, not a byte-for-byte comparison of otherwise identical
solver states. No claim about the 6.99 implementation's source identity is
inferred from inspecting the 6.996 archive.

## Reproduction and limits

With the immutable raw directories available, run:

~~~sh
python scripts/audit_xfoil_polar_layout.py \
  --campaign6996 artifacts/xfoil-source6996-campaign \
  --campaign699 artifacts/xfoil-ci-qualified/extracted/xfoil/campaign \
  --source-dir artifacts/xfoil-upstream/Xfoil/src \
  --source-archive artifacts/xfoil-upstream/xfoil6.996.tgz \
  --geometry-tolerance 0.002 \
  --output results/independent_review/xfoil_polar_layout_audit.json
~~~

The receipt hashes every used polar, panelled geometry, generating section and
case receipt, and verifies the applicable raw hashes against the campaign's
own saved record. The script refuses an uninspected header or source signature.
The side-major layout is always named explicitly as a diagnostic; it is never
an automatic parser fallback.

The separate 6.99 campaign satisfies this particular output contract. Its
other numerical gates, panel sensitivity, transition assumptions and physical
scope remain separate questions documented in
[XFOIL_SECTIONS.md](XFOIL_SECTIONS.md). Isolated planar sections are not the
broad helical rotor or a rotating, shrouded blade row. This audit supplies no
fan curve, ring-benefit estimate, structural qualification or operating limit.
