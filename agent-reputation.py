#!/usr/bin/env python3
"""
Agent Reputation Scorer

Queries on-chain data to score agent reputation based on:
- ERC-8004 registration status
- Contract deployment history  
- Transaction patterns
- Incident record
- Audit certificates
"""

import json
import sys
import subprocess
from dataclasses import dataclass
from typing import Optional, Dict, List
from datetime import datetime

# Contract addresses (Base mainnet)
AGENT_REGISTRY = "0xe6Cef8d9d613E6767FbfAaa50E02Efeb14A010cc"
INCIDENT_CHRONICLE = "0xf15c61b000382f2E8281976Ed2B5A01875884aD1"
AUDIT_CERTIFICATES = "0x28b0596AEc5131698589AcA0eeb55Bd3b4789B59"
ERC8004_REGISTRY = "0x8004A169FB4a3325136EB29fA0ceB6D2e539a432"

@dataclass
class ReputationScore:
    address: str
    overall: int  # 0-100
    category: str  # Bronze/Silver/Gold/Platinum
    breakdown: Dict[str, int]
    details: Dict[str, any]
    timestamp: str

class AgentReputationScorer:
    def __init__(self, rpc_url: str = "https://base.drpc.org"):
        self.rpc_url = rpc_url
        
    def _cast_call(self, contract: str, sig: str, args: str = "") -> Optional[str]:
        """Make a cast call to Base"""
        try:
            cmd = f"cast call {contract} '{sig}' {args} --rpc-url {self.rpc_url}"
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30)
            if result.returncode == 0:
                return result.stdout.strip()
            return None
        except Exception as e:
            print(f"[ERROR] Cast call failed: {e}", file=sys.stderr)
            return None
    
    def check_erc8004_registration(self, address: str) -> Dict:
        """Check if agent is registered with ERC-8004"""
        # Query agentByAddress mapping
        result = self._cast_call(
            ERC8004_REGISTRY,
            "agentByAddress(address)(uint256)",
            address
        )
        
        if result and result != "0":
            agent_id = int(result, 16) if result.startswith("0x") else int(result)
            return {
                "registered": True,
                "agent_id": agent_id,
                "score": 20  # 20 points for registration
            }
        return {"registered": False, "agent_id": None, "score": 0}
    
    def check_registry_score(self, address: str) -> Dict:
        """Check agent's security score in AgentSecurityRegistry"""
        result = self._cast_call(
            AGENT_REGISTRY,
            "getSecurityScore(address)(uint256,uint256,uint256,uint256,uint256)",
            address
        )
        
        if result:
            parts = result.split()
            if len(parts) >= 5:
                scores = [int(p) for p in parts[:5]]
                avg_score = sum(scores) / len(scores)
                return {
                    "has_score": True,
                    "tx_score": scores[0],
                    "behavior_score": scores[1],
                    "time_score": scores[2],
                    "diversity_score": scores[3],
                    "amount_score": scores[4],
                    "average": avg_score,
                    "score": min(int(avg_score / 10), 25)  # Up to 25 points
                }
        return {"has_score": False, "score": 0}
    
    def check_audit_certificates(self, address: str) -> Dict:
        """Check if agent has audit certificates"""
        result = self._cast_call(
            AUDIT_CERTIFICATES,
            "balanceOf(address)(uint256)",
            address
        )
        
        if result:
            balance = int(result, 16) if result.startswith("0x") else int(result)
            if balance > 0:
                return {
                    "has_certificate": True,
                    "count": balance,
                    "score": min(balance * 10, 30)  # Up to 30 points
                }
        return {"has_certificate": False, "count": 0, "score": 0}
    
    def check_incident_record(self, address: str) -> Dict:
        """Check agent's incident history"""
        # Count incidents reported against this agent
        # This is a simplified check - real implementation would query all incidents
        result = self._cast_call(
            INCIDENT_CHRONICLE,
            "incidentCount()(uint256)"
        )
        
        incident_score = 25  # Start with full points
        
        if result:
            total_incidents = int(result, 16) if result.startswith("0x") else int(result)
            # Deduct points if agent has been involved in incidents
            # This is simplified - real logic would check if agent was perpetrator
            return {
                "total_incidents_recorded": total_incidents,
                "score": incident_score  # Simplified - full points if no direct record
            }
        return {"total_incidents_recorded": 0, "score": incident_score}
    
    def get_wallet_stats(self, address: str) -> Dict:
        """Get basic wallet statistics"""
        try:
            # Get transaction count via cast
            cmd = f"cast nonce {address} --rpc-url {self.rpc_url}"
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=10)
            tx_count = int(result.stdout.strip()) if result.returncode == 0 else 0
            
            # Get balance
            cmd = f"cast balance {address} --rpc-url {self.rpc_url}"
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=10)
            balance_wei = int(result.stdout.strip()) if result.returncode == 0 else 0
            balance_eth = balance_wei / 1e18
            
            # Score based on activity
            activity_score = min(tx_count * 2, 15)  # Up to 15 points for activity
            
            return {
                "tx_count": tx_count,
                "balance_eth": balance_eth,
                "score": activity_score
            }
        except Exception as e:
            print(f"[WARN] Could not get wallet stats: {e}", file=sys.stderr)
            return {"tx_count": 0, "balance_eth": 0, "score": 0}
    
    def calculate_reputation(self, address: str) -> ReputationScore:
        """Calculate comprehensive reputation score"""
        address = address.lower()
        
        # Gather all scores
        erc8004 = self.check_erc8004_registration(address)
        registry = self.check_registry_score(address)
        certificates = self.check_audit_certificates(address)
        incidents = self.check_incident_record(address)
        wallet = self.get_wallet_stats(address)
        
        # Calculate total score
        total_score = (
            erc8004["score"] +
            registry["score"] +
            certificates["score"] +
            incidents["score"] +
            wallet["score"]
        )
        
        # Cap at 100
        total_score = min(total_score, 100)
        
        # Determine category
        if total_score >= 90:
            category = "Platinum"
        elif total_score >= 75:
            category = "Gold"
        elif total_score >= 50:
            category = "Silver"
        else:
            category = "Bronze"
        
        return ReputationScore(
            address=address,
            overall=total_score,
            category=category,
            breakdown={
                "erc8004_registration": erc8004["score"],
                "security_score": registry["score"],
                "audit_certificates": certificates["score"],
                "incident_record": incidents["score"],
                "wallet_activity": wallet["score"]
            },
            details={
                "erc8004": erc8004,
                "registry": registry,
                "certificates": certificates,
                "incidents": incidents,
                "wallet": wallet
            },
            timestamp=datetime.utcnow().isoformat()
        )
    
    def format_output(self, score: ReputationScore, output_format: str = "json") -> str:
        """Format reputation score for output"""
        if output_format == "json":
            return json.dumps({
                "address": score.address,
                "reputation_score": score.overall,
                "category": score.category,
                "breakdown": score.breakdown,
                "details": score.details,
                "timestamp": score.timestamp
            }, indent=2)
        
        elif output_format == "table":
            lines = [
                f"╔════════════════════════════════════════════╗",
                f"║     AGENT REPUTATION SCORE                 ║",
                f"╠════════════════════════════════════════════╣",
                f"║ Address:  {score.address[:20]}...          ║",
                f"║ Score:    {score.overall}/100                              ║",
                f"║ Category: {score.category:<12}                   ║",
                f"╠════════════════════════════════════════════╣",
                f"║ Breakdown:                                 ║",
                f"║   ERC-8004 Registration: {score.breakdown['erc8004_registration']:>3}/20    ║",
                f"║   Security Score:        {score.breakdown['security_score']:>3}/25    ║",
                f"║   Audit Certificates:    {score.breakdown['audit_certificates']:>3}/30    ║",
                f"║   Incident Record:       {score.breakdown['incident_record']:>3}/25    ║",
                f"║   Wallet Activity:       {score.breakdown['wallet_activity']:>3}/15    ║",
                f"╚════════════════════════════════════════════╝"
            ]
            return "\n".join(lines)
        
        else:
            # Simple text format
            return f"""
Agent Reputation Score for {score.address}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Overall Score: {score.overall}/100 ({score.category})

Breakdown:
  • ERC-8004 Registration: {score.breakdown['erc8004_registration']}/20 points
  • Security Score:        {score.breakdown['security_score']}/25 points
  • Audit Certificates:    {score.breakdown['audit_certificates']}/30 points
  • Incident Record:       {score.breakdown['incident_record']}/25 points
  • Wallet Activity:       {score.breakdown['wallet_activity']}/15 points

Generated: {score.timestamp}
"""

def main():
    if len(sys.argv) < 2:
        print("Usage: agent-reputation.py <agent_address> [json|table|text]", file=sys.stderr)
        print("\nExample:", file=sys.stderr)
        print(f"  agent-reputation.py 0x120e011fB8a12bfcB61e5c1d751C26A5D33Aae91 table", file=sys.stderr)
        sys.exit(1)
    
    address = sys.argv[1]
    output_format = sys.argv[2] if len(sys.argv) > 2 else "table"
    
    print(f"[INFO] Calculating reputation for {address}...", file=sys.stderr)
    
    scorer = AgentReputationScorer()
    score = scorer.calculate_reputation(address)
    
    print(scorer.format_output(score, output_format))

if __name__ == "__main__":
    main()
