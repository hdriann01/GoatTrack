"""Fitur gerak tambahan untuk potongan IMU berdurasi lima detik."""

import numpy as np


KINDS = ('acc', 'gyro')
FREQ_BANDS = ((0.4, 1.4), (1.4, 3.0), (3.0, 6.0), (6.0, 10.0), (10.0, 12.6))
MOTION_COLUMNS = [
    f'{kind}_{name}'
    for kind in KINDS
    for name in (
        'magnitude_median', 'magnitude_iqr', 'delta_rms', 'delta_p90',
        'dynamic_rms', 'dynamic_p90', 'covariance_middle', 'covariance_largest',
        'frequency_peak', 'frequency_entropy', 'autocorr_peak', 'autocorr_lag',
        *(f'band_{i + 1}_fraction' for i in range(len(FREQ_BANDS))),
    )
] + ['acc_gravity_angle_change', 'acc_gravity_norm_mean']


def motion_values(windows: np.ndarray) -> np.ndarray:
    """Hitung fitur bebas rotasi pada array [window, 125 sampel, 6 sumbu]."""
    if windows.ndim != 3 or windows.shape[1:] != (125, 6):
        raise ValueError('Fitur gerak memerlukan 125 sampel dan enam sumbu IMU.')
    size = windows.shape[1]
    taper = np.hanning(size)[None, :, None]
    hz = np.fft.rfftfreq(size, 1 / 25)
    features = []
    for axes in (windows[:, :, :3], windows[:, :, 3:]):
        magnitude = np.linalg.norm(axes, axis=2)
        dynamic = axes - axes.mean(axis=1, keepdims=True)
        delta = np.linalg.norm(np.diff(axes, axis=1), axis=2)
        dynamic_magnitude = np.linalg.norm(dynamic, axis=2)
        cov = dynamic.transpose(0, 2, 1) @ dynamic / size
        eigvals = np.maximum(0, np.linalg.eigvalsh(cov))
        power = np.square(np.abs(np.fft.rfft(dynamic * taper, axis=1))).sum(axis=2)
        power[:, 0] = 0
        total = power.sum(axis=1, keepdims=True)
        shares = np.divide(power, total, out=np.zeros_like(power), where=total > 0)
        log_shares = np.log(np.maximum(shares, np.finfo(float).tiny))

        # Jumlah autokorelasi antarsampel dinormalisasi dengan energi semua sumbu.
        energy = np.square(dynamic).sum(axis=(1, 2))
        lags = np.arange(6, 36)
        products = np.stack([
            (dynamic[:, :-lag] * dynamic[:, lag:]).sum(axis=(1, 2)) for lag in lags
        ], axis=1)
        correlations = np.divide(products, energy[:, None], out=np.zeros_like(products),
                                 where=energy[:, None] > 0)
        peaks = correlations.argmax(axis=1)
        features.extend([
            np.median(magnitude, axis=1), np.diff(np.quantile(magnitude, [.25, .75], axis=1), axis=0)[0],
            np.sqrt(np.square(delta).mean(axis=1)), np.quantile(delta, .90, axis=1),
            np.sqrt(np.square(dynamic_magnitude).mean(axis=1)), np.quantile(dynamic_magnitude, .90, axis=1),
            eigvals[:, 1], eigvals[:, 2], hz[shares.argmax(axis=1)],
            -(shares * log_shares).sum(axis=1), correlations.max(axis=1),
            np.where(energy > 0, lags[peaks], 0),
            *(shares[:, (hz >= low) & (hz < high)].sum(axis=1) for low, high in FREQ_BANDS),
        ])

    first, last = windows[:, :25, :3].mean(axis=1), windows[:, -25:, :3].mean(axis=1)
    denominator = np.linalg.norm(first, axis=1) * np.linalg.norm(last, axis=1)
    cosine = np.divide((first * last).sum(axis=1), denominator,
                       out=np.ones(len(windows)), where=denominator > 0)
    features.extend([
        np.arccos(np.clip(cosine, -1, 1)),
        np.linalg.norm(windows[:, :, :3].mean(axis=1), axis=1),
    ])
    return np.column_stack(features)
