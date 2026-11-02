/* Compiler-evaluated tests of the exact SDK-independent functions used by TX/RX. */
#include "pulsefi_acquisition.h"

constexpr bool valid_probe()
{
    const char payload[128]="PULSEFI_PROBE_V2,1234abcd,4294967295,25001,25000";
    pf_probe_t parsed={};
    return pf_decode_probe(payload,sizeof(payload),&parsed) && parsed.boot==0x1234abcd &&
        parsed.sequence==UINT32_MAX && parsed.sent_us==25001 && parsed.scheduled_us==25000;
}
constexpr bool bad_probes()
{
    const char negative[128]="PULSEFI_PROBE_V2,1234abcd,-1,25001,25000";
    const char overflow[128]="PULSEFI_PROBE_V2,1234abcd,4294967296,25001,25000";
    const char bad_time[128]="PULSEFI_PROBE_V2,1234abcd,1,9223372036854775808,25000";
    const char reversed[128]="PULSEFI_PROBE_V2,1234abcd,1,24999,25000";
    char padding[128]="PULSEFI_PROBE_V2,1234abcd,1,25001,25000";
    padding[127]='x';
    pf_probe_t parsed={};
    return !pf_decode_probe(negative,128,&parsed) && !pf_decode_probe(overflow,128,&parsed) &&
        !pf_decode_probe(bad_time,128,&parsed) && !pf_decode_probe(reversed,128,&parsed) &&
        !pf_decode_probe(padding,128,&parsed) && !pf_decode_probe(padding,127,&parsed);
}
constexpr bool deadlines()
{
    const auto late=pf_plan_deadline(51000,12500,12500);
    return late.due && late.skipped==3 && late.scheduled_us==50000 && late.next_us==62500 &&
        !pf_plan_deadline(51001,late.next_us,12500).due && !pf_plan_deadline(5,10,0).due &&
        !pf_plan_deadline(INT64_MAX,INT64_MAX-1,12500).due;
}
constexpr bool sequences()
{
    pf_sequence_t state={};
    pf_track_sequence(&state,1,UINT32_MAX);
    pf_track_sequence(&state,1,0);
    pf_track_sequence(&state,1,3);
    pf_track_sequence(&state,1,3);
    pf_track_sequence(&state,1,2);
    pf_track_sequence(&state,2,90);
    return state.gaps==2 && state.duplicates==1 && state.reordered==1 &&
        state.restarts==1 && state.boot==2 && state.sequence==90;
}
constexpr bool recovery()
{
    return pf_recovery_due(true,true,4000,3950,1000,1000,0,0,3,2000,5000) &&
        !pf_recovery_due(true,true,4000,0,1000,1000,0,0,3,2000,5000) &&
        !pf_recovery_due(true,true,4000,3950,1000,1000,3500,1,3,2000,5000) &&
        !pf_recovery_due(true,true,4000,3950,1000,1000,0,3,3,2000,5000) &&
        !pf_recovery_due(false,true,4000,3950,1000,1000,0,0,3,2000,5000) &&
        pf_recovery_due(true,true,1000,950,UINT32_MAX-2000,UINT32_MAX-2000,0,0,3,2000,5000);
}
static_assert(valid_probe(),"Valid V2 probe and uint32 maximum must decode");
static_assert(bad_probes(),"Malformed/overflow/negative/truncated probes must fail");
static_assert(deadlines(),"Delayed timer notifications must not create catch-up bursts");
static_assert(sequences(),"Sequence wrap, restart and reordering must stay distinct");
static_assert(recovery(),"Recovery requires live UDP, elapsed stall/cooldown and remaining attempts");
static_assert(pf_measurement_profile(128,0,20,0,0,2,0),"Legacy OFDM LLTF profile");
static_assert(pf_measurement_profile(128,1,20,0,0,2,0),"HT20 LLTF profile");
static_assert(!pf_measurement_profile(128,1,20,0,0,0,0),"Beacons must not count as measurement CSI");
static_assert(!pf_measurement_profile(256,1,40,0,0,2,0),"Wrong length/bandwidth must not count");
static_assert(!pf_measurement_profile(128,1,20,0,0,2,1),"Aggregated frames must not masquerade as unaggregated probes");
