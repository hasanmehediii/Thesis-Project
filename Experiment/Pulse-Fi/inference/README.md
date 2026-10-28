# Inference

প্রথম implementation হবে saved capture replay। Model artifact এবং তার matching preprocessing profile ছাড়া BPM output হবে না। Live version পরে causal filtering ও latency validation সহ হবে।

Output-এ estimate-এর পাশাপাশি quality status, window time এবং model version থাকবে। Insufficient data-তে null estimate; পুরোনো BPM নতুন result হিসেবে পুনরাবৃত্তি নয়। এখন implementation নেই।
