#pragma once

/* Pure, SDK-independent acquisition logic. Also evaluated by C++ static-assert tests. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
#define PF_INLINE static constexpr
static constexpr char pf_probe_prefix[] = "PULSEFI_PROBE_V2,";
#else
#define PF_INLINE static inline
static const char pf_probe_prefix[] = "PULSEFI_PROBE_V2,";
#endif

#define PF_PROBE_BYTES 128

typedef struct {
    uint32_t boot, sequence;
    int64_t sent_us, scheduled_us;
} pf_probe_t;

PF_INLINE bool pf_number(const char *data, size_t size, size_t *offset,
    unsigned base, uint64_t limit, char delimiter, unsigned exact_digits, uint64_t *value)
{
    uint64_t number = 0;
    unsigned digits = 0;
    while (*offset < size && data[*offset] != delimiter) {
        const char c = data[*offset];
        const unsigned digit = c >= '0' && c <= '9' ? (unsigned)(c-'0') :
            c >= 'a' && c <= 'f' ? (unsigned)(c-'a'+10) :
            c >= 'A' && c <= 'F' ? (unsigned)(c-'A'+10) : 255;
        if (digit >= base || number > (limit-digit)/base) return false;
        number = number*base+digit;
        ++digits;
        ++*offset;
    }
    if (!digits || (exact_digits && digits != exact_digits) || *offset >= size) return false;
    ++*offset;
    *value = number;
    return true;
}

PF_INLINE bool pf_decode_probe(const char *data, size_t size, pf_probe_t *result)
{
    if (!data || !result || size != PF_PROBE_BYTES) return false;
    size_t offset = sizeof(pf_probe_prefix)-1;
    for (size_t i=0; i<offset; ++i) if (data[i] != pf_probe_prefix[i]) return false;
    uint64_t boot=0, sequence=0, sent=0, scheduled=0;
    if (!pf_number(data,size,&offset,16,UINT32_MAX,',',8,&boot) ||
        !pf_number(data,size,&offset,10,UINT32_MAX,',',0,&sequence) ||
        !pf_number(data,size,&offset,10,INT64_MAX,',',0,&sent) ||
        !pf_number(data,size,&offset,10,INT64_MAX,'\0',0,&scheduled) ||
        !scheduled || sent < scheduled) return false;
    while (offset < size) if (data[offset++] != '\0') return false;
    result->boot=(uint32_t)boot;
    result->sequence=(uint32_t)sequence;
    result->sent_us=(int64_t)sent;
    result->scheduled_us=(int64_t)scheduled;
    return true;
}

typedef struct {
    bool due;
    uint32_t skipped, lateness_us;
    int64_t scheduled_us, next_us;
} pf_deadline_t;

PF_INLINE pf_deadline_t pf_plan_deadline(int64_t now, int64_t next, int64_t period)
{
    pf_deadline_t result = {false,0,0,0,next};
    if (period <= 0 || next <= 0 || now < next) return result;
    const int64_t late = now-next;
    const int64_t scheduled = now-late%period;
    if (scheduled > INT64_MAX-period) return result;
    const uint64_t missed = (uint64_t)(late/period);
    result.due=true;
    result.skipped=missed > UINT32_MAX ? UINT32_MAX : (uint32_t)missed;
    result.lateness_us=late > UINT32_MAX ? UINT32_MAX : (uint32_t)late;
    result.scheduled_us=scheduled;
    result.next_us=scheduled+period;
    return result;
}

typedef struct {
    bool seen;
    uint32_t boot, sequence, gaps, duplicates, reordered, restarts;
} pf_sequence_t;

PF_INLINE void pf_track_sequence(pf_sequence_t *state, uint32_t boot, uint32_t sequence)
{
    if (!state->seen || state->boot != boot) {
        if (state->seen) ++state->restarts;
        state->seen=true;
        state->boot=boot;
        state->sequence=sequence;
        return;
    }
    const uint32_t step=sequence-state->sequence;
    if (!step) ++state->duplicates;
    else if (step < UINT32_C(0x80000000)) {
        state->gaps+=step-1;
        state->sequence=sequence;
    } else ++state->reordered;
}

PF_INLINE bool pf_measurement_profile(unsigned length, unsigned sig_mode,
    unsigned bandwidth, unsigned secondary, unsigned stbc, int frame_type, unsigned aggregation)
{
    return length==128 && (sig_mode==0 || sig_mode==1) && bandwidth==20 &&
        secondary==0 && stbc==0 && frame_type==2 && aggregation==0;
}

PF_INLINE bool pf_recovery_due(bool connected, bool udp_seen, uint32_t now_ms,
    uint32_t last_udp_ms, uint32_t last_measurement_ms, uint32_t configured_ms,
    uint32_t last_attempt_ms, unsigned attempts, unsigned limit,
    uint32_t stall_ms, uint32_t cooldown_ms)
{
    return connected && udp_seen && attempts < limit &&
        (uint32_t)(now_ms-last_udp_ms) < 1000 &&
        (uint32_t)(now_ms-last_measurement_ms) >= stall_ms &&
        (uint32_t)(now_ms-configured_ms) >= stall_ms &&
        (!attempts || (uint32_t)(now_ms-last_attempt_ms) >= cooldown_ms);
}

#undef PF_INLINE
