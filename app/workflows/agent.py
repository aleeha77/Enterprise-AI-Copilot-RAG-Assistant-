"""
AI Workflow Automation Agent
Handles automated processing, classification, and routing of requests
"""
import re
from typing import Dict, List, Optional, Tuple
from datetime import datetime
from dataclasses import dataclass
from sqlalchemy.orm import Session

from app.models.workflow import (
    WorkflowRequest, 
    WorkflowLog, 
    RequestType, 
    RequestStatus,
    UrgencyLevel
)
from app.models.document import Document
from app.config import settings


@dataclass
class ClassificationResult:
    """Result of AI classification"""
    urgency: str
    category: str
    risk_score: int
    recommendation: str
    assigned_department: str
    reasoning: str


@dataclass
class ComplianceResult:
    """Result of compliance scan"""
    is_compliant: bool
    risk_level: str
    issues: List[Dict]
    recommendations: List[str]


class WorkflowAgent:
    """
    AI-powered workflow automation agent
    
    Capabilities:
    - Classifies request urgency and category
    - Routes requests to appropriate departments
    - Generates recommendations
    - Logs all actions for audit trail
    """
    
    # Keywords for classification
    URGENCY_KEYWORDS = {
        UrgencyLevel.CRITICAL.value: [
            "urgent", "critical", "emergency", "immediately", "asap",
            "security breach", "data leak", "system down", "production"
        ],
        UrgencyLevel.HIGH.value: [
            "important", "priority", "deadline", "tomorrow", "today",
            "compliance", "audit", "legal", "executive"
        ],
        UrgencyLevel.MEDIUM.value: [
            "soon", "this week", "need", "request", "please",
            "update", "change", "modify"
        ],
        UrgencyLevel.LOW.value: [
            "when possible", "no rush", "whenever", "eventually",
            "nice to have", "suggestion", "feedback"
        ]
    }
    
    CATEGORY_KEYWORDS = {
        RequestType.ACCESS_REQUEST.value: [
            "access", "permission", "role", "grant", "revoke",
            "login", "account", "credentials", "onboarding"
        ],
        RequestType.DOCUMENT_REVIEW.value: [
            "document", "review", "approve", "sign", "policy",
            "procedure", "sop", "manual"
        ],
        RequestType.COMPLIANCE_CHECK.value: [
            "compliance", "audit", "regulation", "gdpr", "hipaa",
            "security", "risk", "assessment"
        ],
        RequestType.IT_SUPPORT.value: [
            "it", "technical", "software", "hardware", "install",
            "error", "bug", "not working", "help"
        ]
    }
    
    DEPARTMENT_ROUTING = {
        RequestType.ACCESS_REQUEST.value: "IT Security",
        RequestType.DOCUMENT_REVIEW.value: "Compliance",
        RequestType.COMPLIANCE_CHECK.value: "Compliance",
        RequestType.IT_SUPPORT.value: "IT Support",
        RequestType.GENERAL.value: "General Support"
    }
    
    def __init__(self):
        """Initialize workflow agent"""
        self.agent_name = "AI_WORKFLOW_AGENT"
    
    def classify_request(self, request: WorkflowRequest) -> ClassificationResult:
        """
        Classify a workflow request using AI analysis
        
        Args:
            request: WorkflowRequest to classify
            
        Returns:
            ClassificationResult with urgency, category, and recommendations
        """
        text = f"{request.title} {request.description}".lower()
        
        # Classify urgency
        urgency = self._classify_urgency(text)
        
        # Classify category
        category = self._classify_category(text)
        
        # Calculate risk score
        risk_score = self._calculate_risk_score(text, urgency, category)
        
        # Generate recommendation
        recommendation = self._generate_recommendation(urgency, category, risk_score)
        
        # Determine routing
        assigned_department = self.DEPARTMENT_ROUTING.get(
            category, "General Support"
        )
        
        # Build reasoning
        reasoning = self._build_reasoning(urgency, category, text)
        
        return ClassificationResult(
            urgency=urgency,
            category=category,
            risk_score=risk_score,
            recommendation=recommendation,
            assigned_department=assigned_department,
            reasoning=reasoning
        )
    
    def _classify_urgency(self, text: str) -> str:
        """Determine urgency level from text"""
        scores = {level: 0 for level in UrgencyLevel}
        
        for level, keywords in self.URGENCY_KEYWORDS.items():
            for keyword in keywords:
                if keyword in text:
                    scores[level] += 1
        
        # Find highest scoring level
        max_level = max(scores, key=scores.get)
        if scores[max_level] > 0:
            return max_level
        return UrgencyLevel.MEDIUM.value
    
    def _classify_category(self, text: str) -> str:
        """Determine request category from text"""
        scores = {cat: 0 for cat in RequestType}
        
        for category, keywords in self.CATEGORY_KEYWORDS.items():
            for keyword in keywords:
                if keyword in text:
                    scores[category] += 1
        
        # Find highest scoring category
        max_category = max(scores, key=scores.get)
        if scores[max_category] > 0:
            return max_category
        return RequestType.GENERAL.value
    
    def _calculate_risk_score(self, text: str, urgency: str, category: str) -> int:
        """
        Calculate risk score (0-100)
        
        Higher scores indicate more attention needed
        """
        score = 0
        
        # Base score from urgency
        urgency_scores = {
            UrgencyLevel.CRITICAL.value: 40,
            UrgencyLevel.HIGH.value: 25,
            UrgencyLevel.MEDIUM.value: 10,
            UrgencyLevel.LOW.value: 0
        }
        score += urgency_scores.get(urgency, 10)
        
        # Category risk
        category_risk = {
            RequestType.ACCESS_REQUEST.value: 30,  # Access changes are risky
            RequestType.COMPLIANCE_CHECK.value: 25,
            RequestType.DOCUMENT_REVIEW.value: 15,
            RequestType.IT_SUPPORT.value: 10,
            RequestType.GENERAL.value: 5
        }
        score += category_risk.get(category, 5)
        
        # Keyword-based risk adjustments
        high_risk_keywords = [
            "admin", "root", "delete", "production", "sensitive",
            "confidential", "personal data", "financial", "executive"
        ]
        for keyword in high_risk_keywords:
            if keyword in text:
                score += 5
        
        return min(score, 100)  # Cap at 100
    
    def _generate_recommendation(
        self, 
        urgency: str, 
        category: str, 
        risk_score: int
    ) -> str:
        """Generate action recommendation"""
        recommendations = []
        
        # Urgency-based recommendations
        if urgency == UrgencyLevel.CRITICAL.value:
            recommendations.append("IMMEDIATE ATTENTION REQUIRED.")
            recommendations.append("Escalate to on-call team if outside business hours.")
        elif urgency == UrgencyLevel.HIGH.value:
            recommendations.append("Priority handling recommended.")
            recommendations.append("Target resolution within 4 hours.")
        
        # Category-based recommendations
        if category == RequestType.ACCESS_REQUEST.value:
            recommendations.append("Verify requester identity and authorization level.")
            recommendations.append("Check against least-privilege principles.")
        elif category == RequestType.COMPLIANCE_CHECK.value:
            recommendations.append("Document all findings for audit trail.")
            recommendations.append("Involve compliance officer if needed.")
        
        # Risk-based recommendations
        if risk_score >= 70:
            recommendations.append("HIGH RISK: Requires manager approval.")
        elif risk_score >= 50:
            recommendations.append("MODERATE RISK: Review carefully before approval.")
        
        return " ".join(recommendations) if recommendations else "Process according to standard procedures."
    
    def _build_reasoning(self, urgency: str, category: str, text: str) -> str:
        """Build explanation of classification"""
        parts = []
        
        # Find which keywords matched
        matched_urgency = []
        for keyword in self.URGENCY_KEYWORDS.get(urgency, []):
            if keyword in text:
                matched_urgency.append(keyword)
        
        matched_category = []
        for keyword in self.CATEGORY_KEYWORDS.get(category, []):
            if keyword in text:
                matched_category.append(keyword)
        
        if matched_urgency:
            parts.append(f"Urgency '{urgency}' detected from keywords: {', '.join(matched_urgency[:3])}")
        
        if matched_category:
            parts.append(f"Category '{category}' detected from keywords: {', '.join(matched_category[:3])}")
        
        return ". ".join(parts) if parts else "Classification based on general analysis."
    
    def process_request(
        self, 
        request: WorkflowRequest, 
        db: Session
    ) -> Tuple[WorkflowRequest, ClassificationResult]:
        """
        Full processing pipeline for a workflow request
        
        Args:
            request: WorkflowRequest to process
            db: Database session
            
        Returns:
            Tuple of (updated request, classification result)
        """
        # Classify
        classification = self.classify_request(request)
        
        # Update request with AI analysis
        request.ai_urgency = classification.urgency
        request.ai_category = classification.category
        request.ai_recommendation = classification.recommendation
        request.risk_score = classification.risk_score
        request.assigned_department = classification.assigned_department
        request.status = RequestStatus.IN_REVIEW.value
        
        # Build summary
        request.ai_summary = (
            f"This {classification.category} request has been classified as "
            f"{classification.urgency} urgency with a risk score of {classification.risk_score}/100. "
            f"Routing to {classification.assigned_department}."
        )
        
        # Log the action
        log = WorkflowLog(
            request_id=request.id,
            action="AI_CLASSIFICATION",
            actor=self.agent_name,
            details=classification.reasoning,
            previous_status=RequestStatus.PENDING.value,
            new_status=RequestStatus.IN_REVIEW.value
        )
        db.add(log)
        
        db.commit()
        db.refresh(request)
        
        return request, classification
    
    def auto_approve(
        self, 
        request: WorkflowRequest, 
        db: Session
    ) -> Tuple[bool, str]:
        """
        Attempt auto-approval for low-risk requests
        
        Returns:
            Tuple of (approved, reason)
        """
        # Only auto-approve low risk requests
        if request.risk_score > 30:
            return False, f"Risk score {request.risk_score} exceeds auto-approval threshold (30)"
        
        if request.ai_urgency in [UrgencyLevel.CRITICAL.value, UrgencyLevel.HIGH.value]:
            return False, f"Urgency level {request.ai_urgency} requires manual review"
        
        # Auto-approve
        previous_status = request.status
        request.status = RequestStatus.APPROVED.value
        request.resolved_at = datetime.utcnow()
        
        log = WorkflowLog(
            request_id=request.id,
            action="AUTO_APPROVED",
            actor=self.agent_name,
            details=f"Low risk ({request.risk_score}/100) request auto-approved",
            previous_status=previous_status,
            new_status=RequestStatus.APPROVED.value
        )
        db.add(log)
        db.commit()
        
        return True, "Request auto-approved due to low risk assessment"


class ComplianceMonitor:
    """
    AI-powered compliance monitoring
    
    Scans documents for potential compliance issues:
    - PII detection
    - Sensitive data patterns
    - Policy violations
    - Security risks
    """
    
    # Patterns to detect
    PII_PATTERNS = {
        "ssn": r"\b\d{3}-\d{2}-\d{4}\b",
        "credit_card": r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b",
        "email": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b",
        "phone": r"\b\d{3}[\s.-]?\d{3}[\s.-]?\d{4}\b",
        "ip_address": r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"
    }
    
    SENSITIVE_KEYWORDS = [
        "password", "secret", "api_key", "api key", "token",
        "private key", "credential", "confidential", "classified",
        "internal only", "do not distribute", "restricted"
    ]
    
    SECURITY_RISKS = [
        "admin access", "root access", "sudo", "backdoor",
        "vulnerability", "exploit", "injection", "xss",
        "sql injection", "remote code"
    ]
    
    def scan_document(self, content: str, document: Document) -> ComplianceResult:
        """
        Scan document content for compliance issues
        
        Args:
            content: Document text content
            document: Document metadata
            
        Returns:
            ComplianceResult with findings
        """
        issues = []
        recommendations = []
        content_lower = content.lower()
        
        # Check for PII
        for pii_type, pattern in self.PII_PATTERNS.items():
            matches = re.findall(pattern, content)
            if matches:
                issues.append({
                    "type": "PII_DETECTED",
                    "subtype": pii_type,
                    "count": len(matches),
                    "severity": "high",
                    "sample": matches[0][:4] + "***" if matches else None
                })
        
        # Check for sensitive keywords
        for keyword in self.SENSITIVE_KEYWORDS:
            if keyword in content_lower:
                issues.append({
                    "type": "SENSITIVE_CONTENT",
                    "keyword": keyword,
                    "severity": "medium"
                })
        
        # Check for security risks
        for risk in self.SECURITY_RISKS:
            if risk in content_lower:
                issues.append({
                    "type": "SECURITY_RISK",
                    "risk": risk,
                    "severity": "high"
                })
        
        # Classification check
        if document.classification == "public":
            if any(i["severity"] == "high" for i in issues):
                issues.append({
                    "type": "CLASSIFICATION_MISMATCH",
                    "message": "Document marked as PUBLIC contains sensitive content",
                    "severity": "critical"
                })
        
        # Calculate risk level
        critical_count = sum(1 for i in issues if i.get("severity") == "critical")
        high_count = sum(1 for i in issues if i.get("severity") == "high")
        
        if critical_count > 0:
            risk_level = "critical"
        elif high_count >= 3:
            risk_level = "high"
        elif high_count >= 1:
            risk_level = "medium"
        elif issues:
            risk_level = "low"
        else:
            risk_level = "none"
        
        # Generate recommendations
        if any(i["type"] == "PII_DETECTED" for i in issues):
            recommendations.append("Redact or remove PII before sharing")
            recommendations.append("Consider upgrading document classification")
        
        if any(i["type"] == "CLASSIFICATION_MISMATCH" for i in issues):
            recommendations.append("URGENT: Reclassify document to appropriate level")
            recommendations.append("Restrict access immediately")
        
        if any(i["type"] == "SECURITY_RISK" for i in issues):
            recommendations.append("Review with security team before approval")
        
        return ComplianceResult(
            is_compliant=len(issues) == 0,
            risk_level=risk_level,
            issues=issues,
            recommendations=recommendations
        )
    
    def generate_report(self, results: List[ComplianceResult]) -> Dict:
        """
        Generate compliance report from multiple scan results
        
        Args:
            results: List of ComplianceResult objects
            
        Returns:
            Summary report dictionary
        """
        total_issues = sum(len(r.issues) for r in results)
        compliant_count = sum(1 for r in results if r.is_compliant)
        
        risk_distribution = {
            "critical": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
            "none": 0
        }
        
        for result in results:
            risk_distribution[result.risk_level] += 1
        
        return {
            "scan_date": datetime.utcnow().isoformat(),
            "documents_scanned": len(results),
            "compliant_documents": compliant_count,
            "non_compliant_documents": len(results) - compliant_count,
            "total_issues_found": total_issues,
            "risk_distribution": risk_distribution,
            "compliance_rate": round(compliant_count / len(results) * 100, 1) if results else 100
        }
