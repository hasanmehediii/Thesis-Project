# Training

Planned own-code components: grouped dataset loader, two-layer LSTM regression model, training loop, checkpoint ও preprocessing artifact writer।

Input `(batch,time,valid_subcarriers)`; supervised output reference BPM। Model structure ও sourced/default choices [architecture](../docs/ARCHITECTURE_BN.md)-এ আছে। Subject/session split window তৈরির আগে; dropout শুধু training-এ।

Reference sensor ও valid labels এখন নেই। তাই এখানে training code, pretrained weights বা measured performance নেই।
