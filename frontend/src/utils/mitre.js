// MITRE ATT&CK Mapping for IoT IDS detections and attack categories

export const MITRE_MAPPINGS = {
  // Detector names
  'Isolation Forest anomaly': {
    tactic: 'Execution',
    tacticId: 'TA0002',
    technique: 'Unusual Execution Behavior',
    techniqueId: 'T1059',
    description: 'Statistical outlier flow indicating unauthorized operational command or anomaly.',
  },
  'Abnormal outbound volume': {
    tactic: 'Exfiltration',
    tacticId: 'TA0010',
    technique: 'Exfiltration Over Alternative Protocol',
    techniqueId: 'T1048',
    description: 'Excessive egress traffic transfer indicating potential sensor data theft or exfiltration.',
  },
  'High connection rate': {
    tactic: 'Impact',
    tacticId: 'TA0040',
    technique: 'Endpoint Denial of Service',
    techniqueId: 'T1499',
    description: 'Burst connection rate saturating IoT network stacks or gateway buffers.',
  },
  'Possible port sweep': {
    tactic: 'Discovery',
    tacticId: 'TA0007',
    technique: 'Network Service Discovery',
    techniqueId: 'T1046',
    description: 'Scanning multiple destination ports on remote assets to map IoT surfaces.',
  },
  'Insecure remote-management service': {
    tactic: 'Initial Access',
    tacticId: 'TA0001',
    technique: 'Remote Services (Unencrypted)',
    techniqueId: 'T1021.004',
    description: 'Cleartext Telnet protocol usage violating baseline IoT hardening policies.',
  },
  'Random Forest attack classification': {
    tactic: 'Lateral Movement',
    tacticId: 'TA0008',
    technique: 'Exploitation of Remote Services',
    techniqueId: 'T1210',
    description: 'Supervised ML model classified flow as malicious attack payload.',
  },

  // Attack types (from classifier)
  shellcode: {
    tactic: 'Execution',
    tacticId: 'TA0002',
    technique: 'Process Injection / Shellcode',
    techniqueId: 'T1055',
  },
  exploits: {
    tactic: 'Initial Access',
    tacticId: 'TA0001',
    technique: 'Exploit Public-Facing Application',
    techniqueId: 'T1190',
  },
  fuzzers: {
    tactic: 'Reconnaissance',
    tacticId: 'TA0043',
    technique: 'Active Scanning / Fuzzing',
    techniqueId: 'T1595.002',
  },
  dos: {
    tactic: 'Impact',
    tacticId: 'TA0040',
    technique: 'Network Denial of Service',
    techniqueId: 'T1498',
  },
  reconnaissance: {
    tactic: 'Discovery',
    tacticId: 'TA0007',
    technique: 'Network Service Discovery',
    techniqueId: 'T1046',
  },
  backdoor: {
    tactic: 'Persistence',
    tacticId: 'TA0003',
    technique: 'Create or Modify System Process',
    techniqueId: 'T1543',
  },
  worms: {
    tactic: 'Lateral Movement',
    tacticId: 'TA0008',
    technique: 'Replication Across Network',
    techniqueId: 'T1210',
  },
  analysis: {
    tactic: 'Reconnaissance',
    tacticId: 'TA0043',
    technique: 'Gather Victim Host Information',
    techniqueId: 'T1592',
  },
  generic: {
    tactic: 'Defense Evasion',
    tacticId: 'TA0005',
    technique: 'Obfuscated Files or Information',
    techniqueId: 'T1027',
  },
}

export function getMitreInfo(nameOrType = '') {
  const key = String(nameOrType).toLowerCase()
  for (const [k, v] of Object.entries(MITRE_MAPPINGS)) {
    if (k.toLowerCase() === key || key.includes(k.toLowerCase())) {
      return v
    }
  }
  return {
    tactic: 'Defense Monitoring',
    tacticId: 'TA0000',
    technique: 'Heuristic Detection',
    techniqueId: 'T1000',
    description: 'Observed anomalous behavior correlated by IDS sensor engines.',
  }
}
