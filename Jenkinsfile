pipeline {
    agent any
    options {
        timeout(time: 15, unit: 'MINUTES')
        disableConcurrentBuilds()
    }
    parameters {
        choice(name: 'CANDIDATE', choices: ['v2', 'rename'],
               description: 'v2 should pass. rename should fail when v1 reads orders.')
    }
    stages {
        stage('Build runner') {
            steps {
                script {
                    env.RUNNER_IMAGE = sh(script: 'docker build --quiet .', returnStdout: true).trim()
                }
            }
        }
        stage('Test and rehearse both databases') {
            steps {
                sh 'bash ci/check.sh "$RUNNER_IMAGE" "$CANDIDATE" "reports-$BUILD_NUMBER"'
            }
            post {
                always {
                    archiveArtifacts artifacts: "reports-${env.BUILD_NUMBER}/**/*", allowEmptyArchive: true
                }
            }
        }
    }
}
