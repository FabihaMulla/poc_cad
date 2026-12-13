"""Compare app pipeline output with the corrected notebook reference (DATA_PIPELINE.md section 10).
Usage: python parity_check.py REFERENCE.npz APP.npz
Exact equality is required when no base removal happened (same device, same seed).
"""
import sys
import numpy as np

ref, app = np.load(sys.argv[1]), np.load(sys.argv[2])
checks = {
    'orientation matrix identical': np.array_equal(ref['M'], app['M']),
    'raw 16k labels identical': np.array_equal(ref['raw16'], app['raw16']),
    'cleaned 16k labels identical': np.array_equal(ref['lab16'], app['lab16']),
    '16k confidence identical': np.array_equal(ref['conf16'], app['conf16']),
}
if int(ref['faces_after_base']) == int(ref['faces_original']):
    checks['original-mesh labels identical'] = np.array_equal(ref['fl'], app['fl'])
    checks['original-mesh confidence identical'] = np.allclose(ref['conf'], app['conf'])
else:
    print('note: base removal fired; the notebook labels the base-removed mesh, the app labels the original mesh')
for k, v in checks.items():
    print(('PASS ' if v else 'FAIL ') + k)
if not np.array_equal(ref['fl'], app['fl']) and ref['fl'].shape == app['fl'].shape:
    print('differing original faces:', int((ref['fl'] != app['fl']).sum()), 'of', len(ref['fl']))
sys.exit(0 if all(checks.values()) else 1)
