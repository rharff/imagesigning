package verifier

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"time"

	"imgsign/pkg/keys"
	"imgsign/pkg/payload"
	"imgsign/pkg/store"
)

type DetailReport struct {
	Valid      bool               `json:"valid"`
	Code       string             `json:"code,omitempty"`
	Algorithm  string             `json:"algorithm"`
	Repository string             `json:"repository"`
	Digest     string             `json:"digest"`
	Key        KeyMetrics         `json:"key"`
	PrivateKey *FileMetrics       `json:"private_key,omitempty"`
	Candidates []CandidateMetrics `json:"candidates"`
	Timing     TimingMetrics      `json:"timing"`
}

type KeyMetrics struct {
	Algorithm string `json:"algorithm"`
	FileBytes int64  `json:"file_bytes"`
}

type FileMetrics struct {
	Path  string `json:"path"`
	Bytes int64  `json:"bytes"`
}

type CandidateMetrics struct {
	Index                int    `json:"index"`
	Foreign              bool   `json:"foreign"`
	Algorithm            string `json:"algorithm,omitempty"`
	PayloadJSONBytes     int    `json:"payload_json_bytes"`
	SigningBytes         int    `json:"signing_bytes"`
	SignatureRawBytes    int    `json:"signature_raw_bytes"`
	SignatureBase64Bytes int    `json:"signature_base64_bytes"`
	ManifestBytes        int64  `json:"manifest_bytes"`
	ConfigBytes          int64  `json:"config_bytes"`
	LayerBytes           int64  `json:"layer_bytes"`
	IndexBytes           int64  `json:"index_bytes"`
	TotalArtifactBytes   int64  `json:"total_artifact_bytes"`
	SignatureValid       bool   `json:"signature_valid"`
}

type TimingMetrics struct {
	ResolveMilliseconds      int64 `json:"resolve_ms"`
	ListMilliseconds         int64 `json:"list_ms"`
	VerificationMilliseconds int64 `json:"verification_ms"`
	TotalMilliseconds        int64 `json:"total_ms"`
}

func VerifyDetail(ctx context.Context, s store.Store, key keys.PublicKey, algorithm, ref string, pubPath, privPath string) (DetailReport, error) {
	start := time.Now()
	report := DetailReport{Algorithm: algorithm, Candidates: []CandidateMetrics{}}
	if key == nil {
		return report, errors.New("public key is required")
	}
	if key.Algorithm() != algorithm {
		return report, fmt.Errorf("algorithm mismatch: public key is %s, but verification requested %s", key.Algorithm(), algorithm)
	}
	pubInfo, err := os.Stat(pubPath)
	if err != nil {
		return report, err
	}
	report.Key = KeyMetrics{Algorithm: key.Algorithm(), FileBytes: pubInfo.Size()}
	if privPath != "" {
		info, err := os.Stat(privPath)
		if err != nil {
			return report, err
		}
		report.PrivateKey = &FileMetrics{Path: privPath, Bytes: info.Size()}
	}

	t := time.Now()
	digest, repo, err := s.Resolve(ctx, ref)
	report.Timing.ResolveMilliseconds = time.Since(t).Milliseconds()
	if err != nil {
		return report, err
	}
	report.Repository, report.Digest = repo, digest

	t = time.Now()
	candidates, err := s.ListSignatures(ctx, repo, digest)
	report.Timing.ListMilliseconds = time.Since(t).Milliseconds()
	if err != nil {
		return report, err
	}
	candidateMetrics, verificationDuration, verifyErr := evaluateCandidates(key, algorithm, repo, digest, candidates, true)
	report.Candidates = candidateMetrics
	report.Timing.VerificationMilliseconds = verificationDuration.Milliseconds()
	report.Timing.TotalMilliseconds = time.Since(start).Milliseconds()
	if verifyErr != nil {
		report.Code = Code(verifyErr)
		return report, verifyErr
	}
	report.Valid = true
	return report, nil
}

func VerifyCandidates(key keys.PublicKey, algorithm, repo, digest string, candidates []store.Candidate) error {
	_, _, err := evaluateCandidates(key, algorithm, repo, digest, candidates, false)
	return err
}

type candidateEvaluation struct {
	signature            []byte
	decodeErr            error
	signatureValid       bool
	decodeDuration       time.Duration
	verificationDuration time.Duration
}

func evaluateCandidates(key keys.PublicKey, algorithm, repo, digest string, candidates []store.Candidate, includeMetrics bool) ([]CandidateMetrics, time.Duration, error) {
	var metrics []CandidateMetrics
	var evaluations []candidateEvaluation
	if includeMetrics {
		metrics = make([]CandidateMetrics, 0, len(candidates))
		evaluations = make([]candidateEvaluation, len(candidates))
		for i, candidate := range candidates {
			evaluation := candidateEvaluation{}
			started := time.Now()
			evaluation.signature, evaluation.decodeErr = base64.StdEncoding.DecodeString(candidate.SigB64)
			evaluation.decodeDuration = time.Since(started)

			metric := CandidateMetrics{
				Index: i, Foreign: candidate.Foreign, Algorithm: candidate.Algorithm,
				PayloadJSONBytes: len(candidate.Payload), SigningBytes: len(payload.SigningBytes(candidate.Payload)),
				SignatureRawBytes: len(evaluation.signature), SignatureBase64Bytes: len(candidate.SigB64),
				ManifestBytes: candidate.ManifestBytes, ConfigBytes: candidate.ConfigBytes, LayerBytes: candidate.LayerBytes,
				IndexBytes: candidate.IndexBytes,
			}
			metric.TotalArtifactBytes = metric.ManifestBytes + metric.ConfigBytes + metric.LayerBytes + metric.IndexBytes
			if evaluation.decodeErr == nil && !candidate.Foreign && (candidate.Algorithm == "" || candidate.Algorithm == algorithm) {
				started = time.Now()
				evaluation.signatureValid = key.Verify(payload.SigningBytes(candidate.Payload), evaluation.signature)
				evaluation.verificationDuration = time.Since(started)
			}
			metric.SignatureValid = evaluation.signatureValid
			metrics = append(metrics, metric)
			evaluations[i] = evaluation
		}
	}

	if len(candidates) == 0 {
		return metrics, 0, &Rejection{NoSignature}
	}
	hasCandidate, hasAlgorithmMismatch := false, false
	started := time.Now()
	// Reuse metric checks while keeping their elapsed time in the decision timing.
	var cachedVerificationDuration time.Duration
	finish := func(err error) ([]CandidateMetrics, time.Duration, error) {
		return metrics, time.Since(started) + cachedVerificationDuration, err
	}
	for i, c := range candidates {
		if c.Foreign {
			continue
		}
		hasCandidate = true
		if len(c.Payload) > 4096 {
			continue
		}
		var signature []byte
		if includeMetrics {
			evaluation := evaluations[i]
			cachedVerificationDuration += evaluation.decodeDuration
			if evaluation.decodeErr != nil {
				continue
			}
			signature = evaluation.signature
		} else {
			var err error
			signature, err = base64.StdEncoding.DecodeString(c.SigB64)
			if err != nil {
				continue
			}
		}
		if c.Algorithm != "" && c.Algorithm != algorithm {
			hasAlgorithmMismatch = true
			continue
		}
		if includeMetrics {
			evaluation := evaluations[i]
			cachedVerificationDuration += evaluation.verificationDuration
			if !evaluation.signatureValid {
				continue
			}
		} else if !key.Verify(payload.SigningBytes(c.Payload), signature) {
			continue
		}
		p, err := payload.Parse(c.Payload)
		if err != nil {
			return finish(&Rejection{BadSignature})
		}
		if p.Algorithm != algorithm {
			return finish(&Rejection{BadSignature})
		}
		if p.Digest != digest {
			return finish(&Rejection{DigestMismatch})
		}
		if p.Repo != repo {
			return finish(&Rejection{RepoMismatch})
		}
		return finish(nil)
	}
	if !hasCandidate {
		return finish(&Rejection{UnsupportedSignature})
	}
	if hasAlgorithmMismatch {
		return finish(&Rejection{AlgorithmMismatch})
	}
	return finish(&Rejection{BadSignature})
}

func (r DetailReport) JSON() ([]byte, error) { return json.MarshalIndent(r, "", "  ") }
