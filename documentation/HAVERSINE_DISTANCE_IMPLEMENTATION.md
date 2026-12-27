# Haversine Distance Implementation — AquaSense AI (Phase 6)

**Module**: `backend/app/services/alternatives/haversine.py` (`haversine_km`)

## Formula
Computes great-circle distance in kilometres using mean Earth radius $R = 6371.0088\text{ km}$:

$$a = \sin^2\left(\frac{\Delta\phi}{2}\right) + \cos(\phi_1)\cos(\phi_2)\sin^2\left(\frac{\Delta\lambda}{2}\right)$$
$$d = 2R \cdot \operatorname{atan2}(\sqrt{a}, \sqrt{1 - a})$$

Validated against Bangalore (`12.9716, 77.5946`) to Mysore (`12.2958, 76.6394`) $\approx 128\text{ km}$ and zero-distance identity (`0.0 km`).
