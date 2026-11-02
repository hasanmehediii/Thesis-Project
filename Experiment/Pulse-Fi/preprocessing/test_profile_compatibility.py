"""Both the new stable OFDM profile and the older HT20 dataset remain usable."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"notebooks"))
from trial_analysis import select_measurement_profile


def row(mode="0",epoch="1"):
    return {"sig_mode":mode,"acquisition_epoch":epoch,"aggregation":"0","csi_len_bytes":"128",
        "bandwidth_mhz":"20","secondary_channel":"0","stbc":"0","frame_type":"2","channel":"6"}


class ProfileChecks(unittest.TestCase):
    def test_new_legacy_ofdm_and_old_ht20_are_selected_separately(self):
        for mode in ("0","1"):
            selected,actual=select_measurement_profile([row(mode),row(mode)])
            self.assertTrue(selected.all())
            self.assertEqual(actual,mode)

    def test_minority_mode_is_not_merged(self):
        selected,mode=select_measurement_profile([row("1"),row("1"),row("0")])
        self.assertEqual(mode,"1")
        self.assertEqual(selected.tolist(),[True,True,False])

    def test_epochs_and_channels_cannot_be_joined(self):
        with self.assertRaises(ValueError): select_measurement_profile([row(epoch="1"),row(epoch="2")])
        other=row(); other["channel"]="11"
        with self.assertRaises(ValueError): select_measurement_profile([row(),other])


if __name__=="__main__":
    unittest.main()
