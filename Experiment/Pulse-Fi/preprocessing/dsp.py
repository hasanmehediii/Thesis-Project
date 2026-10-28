"""Original NumPy DSP for offline Pulse-Fi exploration; no HR training labels.

Equations: analog Butterworth poles -> lowpass/bandpass transform -> bilinear
transform; transposed direct-form-II SOS; polynomial least-squares smoothing;
Welch density estimates; FFT autocorrelation. No third-party source was copied.
Time is axis 0; feature columns remain separate throughout.
"""
import numpy as np


def _matrix(values):
    array = np.asarray(values, dtype=np.float64)
    if array.ndim not in (1, 2) or array.shape[0] < 2 or not np.isfinite(array).all():
        raise ValueError("Expected finite (time,) or (time, features) samples.")
    return (array[:, None] if array.ndim == 1 else array), array.ndim == 1


def contiguous_slices(times, max_gap_seconds=0.05):
    times = np.asarray(times, dtype=float)
    if times.ndim != 1 or len(times) < 2 or not np.isfinite(times).all():
        raise ValueError("Expected at least two finite timestamps.")
    intervals = np.diff(times)
    if np.any(intervals <= 0) or max_gap_seconds <= 0:
        raise ValueError("Timestamps must increase strictly; gap limit must be positive.")
    cuts = np.r_[0, np.flatnonzero(intervals > max_gap_seconds) + 1, len(times)]
    return [slice(int(a), int(b)) for a, b in zip(cuts[:-1], cuts[1:])]


def resample_contiguous(times, values, fs=80.0, max_gap_seconds=0.05):
    """Linear interpolation inside one segment; never extrapolate/bridge big gaps."""
    data, one_dimensional = _matrix(values)
    times = np.asarray(times, dtype=float)
    segments = contiguous_slices(times, max_gap_seconds)
    if len(times) != len(data) or len(segments) != 1 or not np.isfinite(fs) or fs <= 0:
        raise ValueError("Resample one continuous segment at a positive finite rate.")
    count = int(np.floor((times[-1] - times[0]) * fs)) + 1
    grid = times[0] + np.arange(count, dtype=float) / fs
    result = np.column_stack([np.interp(grid, times, data[:, k]) for k in range(data.shape[1])])
    right = np.minimum(np.searchsorted(times, grid, side="left"), len(times)-1)
    left = np.maximum(right-1, 0)
    exact = np.abs(times[right]-grid) < 1e-12
    left[exact] = right[exact]
    nearest_distance = np.minimum(np.abs(grid-times[left]), np.abs(times[right]-grid))
    return {
        "time_s": grid, "values": result[:, 0] if one_dimensional else result,
        "left_source_index": left, "right_source_index": right,
        "nearest_source_distance_s": nearest_distance,
        "source_bracket_gap_s": times[right]-times[left],
    }


def sos_response(sos, frequencies_hz, fs):
    frequencies = np.asarray(frequencies_hz, dtype=float)
    z_inverse = np.exp(-2j*np.pi*frequencies/fs)
    response = np.ones(frequencies.shape, dtype=complex)
    for b0, b1, b2, a0, a1, a2 in np.asarray(sos):
        response *= (b0+b1*z_inverse+b2*z_inverse**2)/(a0+a1*z_inverse+a2*z_inverse**2)
    return response


def butterworth_bandpass_sos(low_hz=0.8, high_hz=2.17, fs=80.0, order=3):
    """N prototype poles give a 2N-order bandpass represented by N biquads."""
    if not (isinstance(order, int) and order >= 1 and 0 < low_hz < high_hz < fs/2):
        raise ValueError("Require integer order>=1 and 0<low<high<Nyquist.")
    lower, upper = 2*fs*np.tan(np.pi*np.array([low_hz, high_hz])/fs)
    bandwidth, centre_squared = upper-lower, lower*upper
    prototype = np.exp(1j*np.pi*(2*np.arange(order)+order+1)/(2*order))
    analog = np.concatenate([np.roots([1.0, -bandwidth*pole, centre_squared]) for pole in prototype])
    digital = (2*fs+analog)/(2*fs-analog)
    if not np.all(np.abs(digital) < 1):
        raise ValueError("Unstable filter poles.")
    remaining = list(digital)
    pairs = []
    while remaining:
        pole = remaining.pop(0)
        if abs(pole.imag) < 1e-10:
            choices = [(abs(candidate.real-pole.real), i) for i, candidate in enumerate(remaining) if abs(candidate.imag) < 1e-10]
        else:
            choices = [(abs(candidate-pole.conjugate()), i) for i, candidate in enumerate(remaining)]
        if not choices:
            raise ValueError("Cannot form real second-order sections.")
        _, index = min(choices)
        partner = remaining.pop(index)
        denominator = np.poly([pole, partner])
        if np.max(np.abs(denominator.imag)) > 1e-8:
            raise ValueError("Pole pairing failed.")
        pairs.append(denominator.real)
    # Start with lower-radius poles to limit intermediate amplification.
    pairs.sort(key=lambda denominator: denominator[2])
    sos = np.array([np.r_[1.0, 0.0, -1.0, denominator] for denominator in pairs])
    digital_centre = fs/np.pi*np.arctan(np.sqrt(centre_squared)/(2*fs))
    gain = 1.0/abs(sos_response(sos, np.array([digital_centre]), fs)[0])
    sos[:, :3] *= gain**(1/order)
    return sos


def sos_filter(sos, values):
    """One forward pass with constant-input steady-state initial conditions."""
    data, one_dimensional = _matrix(values)
    result = data.copy()
    for coefficients in np.asarray(sos, dtype=float):
        b0, b1, b2, a0, a1, a2 = coefficients
        if a0 != 1:
            b0, b1, b2, a1, a2 = np.array([b0, b1, b2, a1, a2])/a0
        steady_output = ((b0+b1+b2)/(1+a1+a2))*result[0]
        z0 = steady_output-b0*result[0]
        z1 = b2*result[0]-a2*steady_output
        filtered = np.empty_like(result)
        for i, value in enumerate(result):
            output = b0*value+z0
            z0 = b1*value-a1*output+z1
            z1 = b2*value-a2*output
            filtered[i] = output
        result = filtered
    return result[:, 0] if one_dimensional else result


def zero_phase_sos(sos, values, pad_samples=21):
    """Odd extension, forward/reverse SOS passes; offline and noncausal."""
    data, one_dimensional = _matrix(values)
    if not isinstance(pad_samples, int) or pad_samples < 1 or len(data) <= pad_samples+1:
        raise ValueError("Signal too short for requested odd padding.")
    left = 2*data[0]-data[pad_samples:0:-1]
    right = 2*data[-1]-data[-2:-pad_samples-2:-1]
    extended = np.concatenate([left, data, right])
    forward = sos_filter(sos, extended)
    backward = sos_filter(sos, forward[::-1])[::-1]
    result = backward[pad_samples:-pad_samples]
    return result[:, 0] if one_dimensional else result


def savgol_coefficients(window_length=15, polynomial_order=3):
    if window_length % 2 != 1 or not 0 <= polynomial_order < window_length:
        raise ValueError("Use odd window length and polynomial order below it.")
    positions = np.arange(window_length, dtype=float)-window_length//2
    design = np.vander(positions, polynomial_order+1, increasing=True)
    return np.linalg.pinv(design)[0]


def savgol_smooth(values, window_length=15, polynomial_order=3):
    """Centered local-polynomial smoothing; polynomial fits at the two edges."""
    data, one_dimensional = _matrix(values)
    coefficients = savgol_coefficients(window_length, polynomial_order)
    if len(data) < window_length:
        raise ValueError("Signal shorter than smoothing window.")
    half = window_length//2
    if half == 0:
        return data[:, 0].copy() if one_dimensional else data.copy()
    result = np.empty_like(data)
    windows = np.lib.stride_tricks.sliding_window_view(data, window_length, axis=0)
    result[half:-half] = np.tensordot(windows, coefficients, axes=([-1], [0]))
    positions = np.arange(window_length, dtype=float)
    design = np.vander(positions, polynomial_order+1, increasing=True)
    inverse = np.linalg.pinv(design)
    result[:half] = design[:half]@(inverse@data[:window_length])
    result[-half:] = design[-half:]@(inverse@data[-window_length:])
    return result[:, 0] if one_dimensional else result


def welch_psd(values, fs=80.0, nperseg=1600, overlap=0.5):
    """Mean one-sided Hann periodograms; no zero padding, density units per Hz."""
    data, one_dimensional = _matrix(values)
    if not isinstance(nperseg, int) or not 8 <= nperseg <= len(data) or not 0 <= overlap < 1 or fs <= 0:
        raise ValueError("Invalid Welch length, overlap or rate.")
    step = nperseg-int(nperseg*overlap)
    starts = np.arange(0, len(data)-nperseg+1, step)
    window = .5-.5*np.cos(2*np.pi*np.arange(nperseg)/nperseg)
    spectra = []
    for start in starts:
        segment = data[start:start+nperseg]
        tapered = (segment-segment.mean(axis=0))*window[:, None]
        density = np.abs(np.fft.rfft(tapered, axis=0))**2/(fs*np.sum(window**2))
        density[1:-1 if nperseg % 2 == 0 else None] *= 2
        spectra.append(density)
    power = np.mean(spectra, axis=0)
    return {
        "frequency_hz": np.fft.rfftfreq(nperseg, 1/fs),
        "density": power[:, 0] if one_dimensional else power,
        "segment_count": len(starts), "segment_starts": starts,
        "frequency_bin_hz": fs/nperseg, "hann_enbw_hz": 1.5*fs/nperseg,
    }


def normalized_autocorrelation(values, fs=80.0, max_lag_seconds=2.0):
    """Biased, demeaned ACF normalized at zero lag; no peak-to-HR assertion."""
    data, one_dimensional = _matrix(values)
    data = data-data.mean(axis=0)
    nfft = 1 << (2*len(data)-1).bit_length()
    transformed = np.fft.rfft(data, n=nfft, axis=0)
    correlation = np.fft.irfft(transformed*transformed.conj(), n=nfft, axis=0).real
    if np.any(correlation[0] <= np.finfo(float).tiny):
        raise ValueError("ACF undefined for constant features.")
    count = min(int(max_lag_seconds*fs)+1, len(data))
    correlation = correlation[:count]/correlation[0]
    return np.arange(count)/fs, correlation[:, 0] if one_dimensional else correlation


def acf_peak(lags, correlation, low_hz=0.8, high_hz=2.17):
    """Strongest positive interior local maximum in a predetermined lag range."""
    candidates = np.flatnonzero((correlation[1:-1] > correlation[:-2]) &
                               (correlation[1:-1] >= correlation[2:]))+1
    candidates = candidates[(lags[candidates] >= 1/high_hz) &
                            (lags[candidates] <= 1/low_hz) & (correlation[candidates] > 0)]
    if not len(candidates):
        return None
    index = int(candidates[np.argmax(correlation[candidates])])
    return {"lag_s": float(lags[index]), "acf": float(correlation[index]),
            "equivalent_bpm": float(60/lags[index])}
