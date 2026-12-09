import math
from pathlib import Path
import tempfile
import unittest
import numpy as np
from archimedefan.foam_io import polyhedron_centroids,read_patch_scalars,read_patch_vectors,read_internal_scalars,mesh_flux_balance


FACES=[(0,3,2,1),(4,5,6,7),(0,4,7,3),(1,2,6,5),(0,1,5,4),(3,7,6,2)]


class OpenFOAMGeometryTests(unittest.TestCase):
    def test_shifted_rectangular_prism_exact_volume_centroid(self):
        points=np.asarray([(0,0,0),(1,0,0),(1,2,0),(0,2,0),
                           (0,0,3),(1,0,3),(1,2,3),(0,2,3)],dtype=float)+[100,200,-50]
        centres,volumes=polyhedron_centroids(points,FACES,[0]*6,[])
        np.testing.assert_allclose(centres,[[100.5,201,-48.5]],rtol=0,atol=1e-12)
        self.assertAlmostEqual(volumes[0],6.,places=12)

    def test_annular_wedge_centroid_is_not_arithmetic_radius(self):
        a,b,length,theta=.02,.03,.06,math.radians(.5)
        c,s=math.cos(theta/2),math.sin(theta/2)
        points=[(a*c,-a*s,0),(b*c,-b*s,0),(b*c,b*s,0),(a*c,a*s,0),
                (a*c,-a*s,length),(b*c,-b*s,length),(b*c,b*s,length),(a*c,a*s,length)]
        centres,volumes=polyhedron_centroids(points,FACES,[0]*6,[])
        x=(2/3)*c*(b**3-a**3)/(b**2-a**2)
        np.testing.assert_allclose(centres,[[x,0,length/2]],rtol=1e-12,atol=1e-15)
        self.assertAlmostEqual(volumes[0]/(.5*math.sin(theta)*(b*b-a*a)*length),1.,places=12)
        self.assertGreater(abs(x-(a+b)/2),1e-4)

    def test_reversed_face_is_rejected(self):
        points=[(0,0,0),(1,0,0),(1,1,0),(0,1,0),(0,0,1),(1,0,1),(1,1,1),(0,1,1)]
        faces=list(FACES)
        faces[0]=tuple(reversed(faces[0]))
        with self.assertRaises(ValueError):
            polyhedron_centroids(points,faces,[0]*6,[])

    def test_open_cell_is_rejected_even_when_local_volumes_are_positive(self):
        points=[(0,0,0),(1,0,0),(1,1,0),(0,1,0),(0,0,1),(1,0,1),(1,1,1),(0,1,1)]
        with self.assertRaisesRegex(ValueError,"not closed"):
            polyhedron_centroids(points,FACES[:-1],[0]*5,[])

    def test_shared_face_uses_opposite_orientation_for_neighbour(self):
        points,index,records=[],{},{}
        corners=[(0,0,0),(1,0,0),(1,1,0),(0,1,0),
                 (0,0,1),(1,0,1),(1,1,1),(0,1,1)]
        for cell in (0,1):
            labels=[]
            for x,y,z in corners:
                point=(x+cell,y,z)
                if point not in index:
                    index[point]=len(points)
                    points.append(point)
                labels.append(index[point])
            for face in FACES:
                polygon=[labels[i] for i in face]
                key=tuple(sorted(polygon))
                if key in records:
                    records[key][2]=cell
                else:
                    records[key]=[polygon,cell,None]
        ordered=sorted(records.values(),key=lambda record:record[2] is None)
        centres,volumes=polyhedron_centroids(points,[r[0] for r in ordered],
            [r[1] for r in ordered],[r[2] for r in ordered if r[2] is not None])
        np.testing.assert_allclose(centres,[[.5,.5,.5],[1.5,.5,.5]],rtol=0,atol=1e-14)
        np.testing.assert_allclose(volumes,[1,1],rtol=0,atol=1e-14)

    def test_patch_flux_sign_and_count_are_preserved(self):
        text='boundaryField { front { type calculated; value nonuniform List<scalar> 3 (-1 -2 -3); } back { value uniform 2; } }'
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"phi"
            path.write_text(text)
            np.testing.assert_equal(read_patch_scalars(path,"front",size=3),[-1,-2,-3])
            np.testing.assert_equal(read_patch_scalars(path,"back",size=3),[2,2,2])
            with self.assertRaises(ValueError):
                read_patch_scalars(path,"front",size=4)

    def test_scalar_fields_reject_nonfinite_or_wrong_count(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"p"
            path.write_text('internalField nonuniform List<scalar> 3 (1 2 3);')
            np.testing.assert_equal(read_internal_scalars(path,size=3),[1,2,3])
            with self.assertRaises(ValueError):
                read_internal_scalars(path,size=2)

    def test_omitted_zero_gradient_value_uses_actual_patch_owner_addressing_only(self):
        with tempfile.TemporaryDirectory() as temp:
            case=Path(temp);mesh=case/'constant/polyMesh';mesh.mkdir(parents=True)
            folder=case/'200';folder.mkdir();header='FoamFile { format ascii; }\n'
            (mesh/'owner').write_text(header+'3\n(0 1 0)\n')
            (mesh/'neighbour').write_text(header+'1\n(1)\n')
            (mesh/'boundary').write_text(header+'1\n(\ninlet { nFaces 2; startFace 1; }\n)\n')
            path=folder/'p';path.write_text('internalField nonuniform List<scalar> 2 (3 7); boundaryField { inlet { type zeroGradient; } }')
            np.testing.assert_equal(read_patch_scalars(path,'inlet',size=2,zero_gradient_case=case),[7,3])
            with self.assertRaises(ValueError):
                read_patch_scalars(path,'inlet',size=2)
            path.write_text('internalField nonuniform List<scalar> 2 (3 7); boundaryField { inlet { type calculated; } }')
            with self.assertRaises(ValueError):
                read_patch_scalars(path,'inlet',size=2,zero_gradient_case=case)
            path.write_text('internalField uniform nan;')
            with self.assertRaises(ValueError):
                read_internal_scalars(path,size=2)

    def test_boundary_vectors_are_actual_values_not_optional_tangential_setting(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'U'
            path.write_text('boundaryField { front { tangentialVelocity uniform (9 9 9); value nonuniform List<vector> 2 ((0 1 2) (0 3 4)); } }')
            np.testing.assert_equal(read_patch_vectors(path,'front',size=2),[[0,1,2],[0,3,4]])
            with self.assertRaises(ValueError):
                read_patch_vectors(path,'front',size=3)
            path.write_text('boundaryField { front { value uniform (0 nan 0); } }')
            with self.assertRaises(ValueError):
                read_patch_vectors(path,'front',size=2)

    def test_flux_assembly_detects_local_imbalance_despite_closed_global_balance(self):
        # Two cells: one internal face, inlet, outlet and one zero wall each.
        # Both domains have zero global imbalance; the perturbed internal flux
        # must nevertheless reveal equal/opposite local residuals.
        with tempfile.TemporaryDirectory() as temp:
            case=Path(temp)
            mesh=case/'constant/polyMesh'
            mesh.mkdir(parents=True)
            folder=case/'100'
            folder.mkdir()
            header='FoamFile { format ascii; }\n'
            (mesh/'owner').write_text(header+'5\n(0 0 1 0 1)\n')
            (mesh/'neighbour').write_text(header+'1\n(1)\n')
            (mesh/'boundary').write_text(header+'3\n(\nfront { nFaces 1; startFace 1; }\nback { nFaces 1; startFace 2; }\nwall { nFaces 2; startFace 3; }\n)\n')
            def write_phi(internal):
                (folder/'phi').write_text(f'dimensions [0 3 -1 0 0 0 0];\ninternalField uniform {internal};\nboundaryField {{ front {{ value uniform -2; }} back {{ value uniform 2; }} wall {{ value uniform 0; }} }}')
            write_phi(2)
            balanced=mesh_flux_balance(case,folder)
            self.assertEqual(balanced['sum_abs_cell_flux_imbalance_over_axial_flux'],0)
            write_phi(3)
            imbalanced=mesh_flux_balance(case,folder)
            self.assertEqual(imbalanced['signed_global_flux_imbalance_over_axial_flux'],0)
            self.assertEqual(imbalanced['sum_abs_cell_flux_imbalance_over_axial_flux'],1)


if __name__=="__main__":
    unittest.main()
