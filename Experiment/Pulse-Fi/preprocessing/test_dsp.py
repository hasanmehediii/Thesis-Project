"""Independent mathematical checks for the original numerical implementation."""
import unittest
import numpy as np
from preprocessing.dsp import (acf_peak, butterworth_bandpass_sos, contiguous_slices,
    normalized_autocorrelation, resample_contiguous, savgol_coefficients,
    savgol_smooth, sos_response, welch_psd, zero_phase_sos)


class DSPChecks(unittest.TestCase):
    def test_butterworth_matches_analytic_prewarped_response(self):
        fs, low, high, order = 80., .8, 2.17, 3
        sos = butterworth_bandpass_sos(low, high, fs, order)
        frequencies = np.array([.1, .3, low, 1., 1.5, high, 4., 10., 30.])
        lo, hi = 2*fs*np.tan(np.pi*np.array([low, high])/fs)
        omega = 2*fs*np.tan(np.pi*frequencies/fs)
        normalized = np.abs((omega**2-lo*hi)/((hi-lo)*omega))
        expected = 1/np.sqrt(1+normalized**(2*order))
        np.testing.assert_allclose(abs(sos_response(sos, frequencies, fs)), expected, rtol=1e-10, atol=1e-12)
        np.testing.assert_allclose(abs(sos_response(sos, np.array([low, high]), fs)), 1/np.sqrt(2), atol=1e-12)

    def test_forward_backward_gain_and_zero_phase(self):
        fs = 80.
        t = np.arange(80*60)/fs
        sos = butterworth_bandpass_sos()
        signal = np.sin(2*np.pi*1.5*t)+.7*np.sin(2*np.pi*.25*t)+.4*np.sin(2*np.pi*8*t)
        expected = sum(amplitude*abs(sos_response(sos, np.array([f]), fs)[0])**2*np.sin(2*np.pi*f*t)
                       for f, amplitude in [(1.5,1),(.25,.7),(8,.4)])
        actual = zero_phase_sos(sos, signal)
        np.testing.assert_allclose(actual[800:-800], expected[800:-800], atol=2e-5)
        np.testing.assert_allclose(zero_phase_sos(sos, np.ones(len(t))*25), 0, atol=1e-11)

    def test_savgol_preserves_cubic_including_edges(self):
        t = np.linspace(-1,1,150)
        cubic = 3*t**3-2*t**2+7*t+4
        np.testing.assert_allclose(savgol_smooth(cubic), cubic, atol=1e-11)
        coefficients = savgol_coefficients()
        np.testing.assert_allclose(coefficients, coefficients[::-1], atol=1e-13)
        self.assertAlmostEqual(float(coefficients.sum()),1.,places=13)
        np.testing.assert_array_equal(savgol_smooth(cubic,1,0),cubic)

    def test_welch_frequency_and_power_for_known_sine(self):
        fs = 80.
        t = np.arange(4000)/fs
        power = welch_psd(2*np.sin(2*np.pi*1.5*t),fs,1600)
        self.assertAlmostEqual(power['frequency_hz'][np.argmax(power['density'])],1.5)
        self.assertAlmostEqual(float(power['density'].sum()*(fs/1600)),2.,places=11)
        self.assertEqual(power['segment_count'],4)
        # Odd FFT length: positive-frequency scaling must include the final bin.
        sample=np.random.default_rng(11).normal(size=99)
        window=.5-.5*np.cos(2*np.pi*np.arange(99)/99)
        odd=welch_psd(sample,fs,99,0)
        expected=np.sum(((sample-sample.mean())*window)**2)/np.sum(window**2)
        self.assertAlmostEqual(float(odd['density'].sum()*fs/99),float(expected),places=12)

    def test_acf_period_and_no_forced_peak(self):
        t = np.arange(4000)/80
        lag, acf = normalized_autocorrelation(np.sin(2*np.pi*1.6*t))
        peak = acf_peak(lag,acf)
        self.assertAlmostEqual(peak['lag_s'],.625,places=10)
        self.assertIsNone(acf_peak(lag,np.exp(-lag)))
        with self.assertRaises(ValueError): normalized_autocorrelation(np.ones(100))

    def test_resampling_linear_trace_and_gap_rejection(self):
        times = np.array([0,.012,.026,.039,.051])
        source = np.column_stack([2*times+1,-3*times])
        result = resample_contiguous(times,source)
        np.testing.assert_allclose(result['values'][:,0],2*result['time_s']+1)
        np.testing.assert_allclose(result['values'][:,1],-3*result['time_s'])
        self.assertLessEqual(result['time_s'][-1],times[-1])
        self.assertEqual(len(contiguous_slices([0,.01,.2,.21])),2)
        with self.assertRaises(ValueError): resample_contiguous([0,.01,.2,.21],np.arange(4))
        with self.assertRaises(ValueError): contiguous_slices([0,.01,.005])

    def test_multifeature_and_invalid_parameters(self):
        t = np.arange(1000)/80
        first = np.sin(2*np.pi*1.5*t)
        data = np.column_stack([first,2*first])
        filtered = zero_phase_sos(butterworth_bandpass_sos(),data)
        np.testing.assert_allclose(filtered[:,1],2*filtered[:,0],atol=1e-12)
        for params in [(0,2.17,80,3),(.8,41,80,3),(.8,2.17,80,0)]:
            with self.assertRaises(ValueError): butterworth_bandpass_sos(*params)
        with self.assertRaises(ValueError): zero_phase_sos(butterworth_bandpass_sos(),np.ones(10))
        with self.assertRaises(ValueError): savgol_smooth(np.ones(30),14,3)


if __name__ == '__main__':
    unittest.main()
