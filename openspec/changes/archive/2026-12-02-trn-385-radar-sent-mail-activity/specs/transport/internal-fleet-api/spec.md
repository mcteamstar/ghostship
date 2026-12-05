# Spec Delta

## ADDED Requirements

### Requirement: Internal mail activity summary is secret-protected
Transport SHALL expose `GET /internal/crews/mail-activity` to return one aggregate activity summary per registered crew. The endpoint SHALL require `X-Transport-Token` and SHALL NOT change the registry-only contract of `GET /internal/crews`.

#### Scenario: Radar reads fleet mail activity
- **WHEN** Radar requests the summary with a valid `X-Transport-Token`
- **THEN** Transport returns each registered crew's retained unique crew-sent message total and its trailing 60-minute activity in 60 one-minute buckets
- **AND** the response contains no message subjects, bodies, Message-IDs or sender addresses

#### Scenario: Message copies go to multiple mailboxes
- **WHEN** the same crew-sent message is delivered to multiple recipient mailboxes
- **THEN** Transport counts its Message-ID once across the crew's mailboxes
- **AND** messages from `admiral@localhost` are excluded from the crew-sent totals and time buckets

#### Scenario: Activity window uses delivery time
- **WHEN** Transport assigns a retained message to a one-minute activity bucket
- **THEN** it uses the Maildir delivery timestamp rather than the sender-provided `Date` header
- **AND** messages older than 60 minutes remain in the retained total but fall outside the activity window

#### Scenario: Stopped crew activity is read without waking it
- **WHEN** a registered crew is stopped and its mailbox files are readable
- **THEN** Transport returns its activity summary from the existing container filesystem without starting the crew or calling its gateway

#### Scenario: One crew's mailbox is unavailable
- **WHEN** Transport cannot read a registered crew's complete mailbox source
- **THEN** that crew is marked unavailable rather than reported as zero or partial data
- **AND** other crews' complete summaries remain available in the response

#### Scenario: Missing or invalid transport token
- **WHEN** a request omits or supplies an invalid `X-Transport-Token`
- **THEN** Transport returns HTTP 401 without returning mail activity data
