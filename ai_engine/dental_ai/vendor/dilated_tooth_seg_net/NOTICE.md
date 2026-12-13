# Vendored upstream code (do not edit)

Source: https://github.com/LucasKre/dilated_tooth_seg_net
Commit: 3c3f7c602d4765de6eb8b3e94255fff69cc733fa (2024-06-10)
Paper: Krenmayr et al., "DilatedToothSegNet", Journal of Imaging Informatics in Medicine, 2024.

Files copied verbatim: models/dilated_tooth_seg_network.py, models/layer.py,
dataset/preprocessing.py, dataset/mesh_dataset.py, utils/teeth_numbering.py, utils/mesh_io.py.

The upstream repository has no licence file. Use is limited to this academic research POC.
The notebook's sed patches only change training (loss weights, LR scheduler verbose flag,
checkpoint monitor, dataset check); none of them affects inference, so they are not applied.
The upstream `_teeth_labels` names and `_teeth_codes_lower/_upper` dict names are mislabelled;
use dental_ai.fdi instead.
